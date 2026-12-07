# coding=utf-8
"""Version 1. Cells use y, x, z order, with z changing fastest."""
import base64
import hashlib
import re
import struct
import time
import zlib
from itertools import groupby
from skybluetech_scripts.tooldelta.utils.py_comp import py2_long, py2_unicode, py2_xrange

LIMIT = (64, 32, 64)
DIRECTIONS = ("north", "east", "south", "west")
FORWARD = ((0, 0, -1), (1, 0, 0), (0, 0, 1), (-1, 0, 0))
BASE91 = ('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
          '!#$%&()*+,./:;<=>?@[]^_`{|}~"')
BASE91_DIGITS = dict((ch, i) for i, ch in enumerate(BASE91))
NAME = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+\Z")
MAX_BYTES = 2 * 1024 * 1024
MAX_BLOB_BYTES = 48 * 1024
MAX_B64_CHARS = ((MAX_BLOB_BYTES + 2) // 3) * 4 + 16
MAX_NAME_LENGTH = 24
NET_CHUNK_SIZE = 16000
MAX_NET_CHUNKS = (MAX_B64_CHARS + NET_CHUNK_SIZE - 1) // NET_CHUNK_SIZE + 2
LOCAL_MAX_ENTRIES = 64
PUBLIC_MAX_ENTRIES = 100


def as_text(value):
    if value is None:
        return py2_unicode("")
    return value if isinstance(value, py2_unicode) else value.decode("utf-8", "ignore")


def as_utf8(value):
    if value is None:
        return ""
    if isinstance(value, py2_unicode):
        return value.encode("utf-8") if py2_unicode is not str else value
    return value


def normalize_name(value, default="未命名蓝图"):
    text = as_text(value)
    cleaned = []
    skip_code = False
    for ch in text:
        if skip_code:
            skip_code = False
            continue
        if ch == u"\u00a7":
            skip_code = True
            continue
        if ch in (py2_unicode("\r"), py2_unicode("\n"), py2_unicode("\t")):
            cleaned.append(py2_unicode(" "))
        elif ord(ch) >= 32 and ord(ch) != 127:
            cleaned.append(ch)
    result = py2_unicode("").join(cleaned).strip()
    if not result:
        result = as_text(default)
    if len(result) > MAX_NAME_LENGTH:
        result = result[:MAX_NAME_LENGTH]
    return as_utf8(result)


def blob_hash(blob):
    return str(hashlib.new("md5", bytes(blob)).hexdigest()[:16])


def encode_blob(blob):
    raw = bytes(blob)
    if not 0 < len(raw) <= MAX_BLOB_BYTES:
        raise ValueError("size")
    encoded = base64.b64encode(raw)
    return encoded.decode("ascii") if not isinstance(encoded, str) else encoded


def decode_snapshot(encoded):
    if not isinstance(encoded, (str, py2_unicode)):
        raise ValueError("format")
    text = as_text(encoded).strip()
    if not 0 < len(text) <= MAX_B64_CHARS:
        raise ValueError("size")
    try:
        raw_ascii = text.encode("ascii")
        blob = base64.b64decode(raw_ascii)
    except (UnicodeEncodeError, TypeError, ValueError):
        raise ValueError("base64")
    if not 0 < len(blob) <= MAX_BLOB_BYTES:
        raise ValueError("size")
    try:
        snapshot = unpack(blob)
    except (zlib.error, struct.error):
        raise ValueError("gzip")
    return blob, snapshot


def decode_blob(encoded):
    blob, _ = decode_snapshot(encoded)
    return blob


def summarize_snapshot(snapshot):
    size, _, _, groups = snapshot
    blocks = 0
    ordered = []
    for (name, aux), indices in groups.items():
        count = len(indices)
        blocks += count
        ordered.append((count, name, aux))
    ordered.sort(key=lambda item: (-item[0], item[1], item[2]))
    return {
        "size": [int(size[0]), int(size[1]), int(size[2])],
        "blocks": int(blocks),
        "material_types": len(groups),
        "top_blocks": [[name, int(aux)] for _, name, aux in ordered[:5]],
    }


def format_size_label(size):
    if isinstance(size, (list, tuple)) and len(size) == 3:
        return "%d×%d×%d" % (int(size[0]), int(size[1]), int(size[2]))
    return "?"


def format_bytes(byte_size):
    byte_size = int(byte_size or 0)
    if byte_size < 1024:
        return "%d B" % byte_size
    return "%.1f KB" % (byte_size / 1024.0)


def split_chunks(text, chunk_size=NET_CHUNK_SIZE):
    text = as_utf8(text)
    if not text:
        return [""]
    return [text[i:i + chunk_size] for i in py2_xrange(0, len(text), chunk_size)]


class ChunkAssembler(object):
    def __init__(self, max_pending=4, ttl=15.0):
        self.max_pending = max_pending
        self.ttl = ttl
        self._pending = {}

    def _prune(self, now):
        expired = [key for key, item in self._pending.items() if now - item["ts"] > self.ttl]
        for key in expired:
            self._pending.pop(key, None)

    def feed(self, owner, tx_id, index, total, chunk, meta=None):
        now = time.time()
        self._prune(now)
        if (not isinstance(tx_id, (str, py2_unicode)) or not tx_id
                or isinstance(index, bool) or isinstance(total, bool)
                or not isinstance(index, (int, py2_long)) or not isinstance(total, (int, py2_long))
                or not 1 <= total <= MAX_NET_CHUNKS or not 0 <= index < total
                or not isinstance(chunk, (str, py2_unicode))
                or len(chunk) > NET_CHUNK_SIZE + 64):
            raise ValueError("chunk")
        index = int(index)
        total = int(total)
        key = (owner, as_utf8(tx_id))
        entry = self._pending.get(key)
        if entry is None:
            owner_keys = [k for k in self._pending if k[0] == owner]
            if len(owner_keys) >= self.max_pending:
                oldest = min(owner_keys, key=lambda k: self._pending[k]["ts"])
                self._pending.pop(oldest, None)
            entry = {"total": total, "parts": {}, "meta": meta, "ts": now}
            self._pending[key] = entry
        elif entry["total"] != total:
            self._pending.pop(key, None)
            raise ValueError("chunk_total")
        else:
            entry["ts"] = now
            if meta is not None and entry["meta"] is None:
                entry["meta"] = meta
        entry["parts"][index] = as_utf8(chunk)
        if len(entry["parts"]) < total:
            return None, None
        self._pending.pop(key, None)
        joined = "".join(entry["parts"][i] for i in py2_xrange(total))
        return joined, entry["meta"]

    def drop_owner(self, owner):
        for key in [k for k in self._pending if k[0] == owner]:
            self._pending.pop(key, None)

    def clear(self):
        self._pending.clear()


def bounds(first, last):
    low = tuple(min(a, b) for a, b in zip(first, last))
    return low, tuple(abs(a - b) + 1 for a, b in zip(first, last))


def rotate(pos, turns):
    x, y, z = pos
    return ((x, y, z), (-z, y, x), (-x, y, -z), (z, y, -x))[turns % 4]


def local(index, size):
    y, rest = divmod(index, size[0] * size[2])
    x, z = divmod(rest, size[2])
    return x, y, z


def linear(pos, size):
    x, y, z = pos
    return (y * size[0] + x) * size[2] + z


def front(pos, facing):
    return tuple(a + b for a, b in zip(pos, FORWARD[facing]))


def material_key(name, aux):
    # NetEase's pick-block stack for chests may carry a facing aux.
    if name in ("minecraft:chest", "minecraft:trapped_chest", "minecraft:ender_chest"):
        return name, 0
    return name, aux


def world(pos, anchor, origin, turns):
    delta = rotate(tuple(a - b for a, b in zip(pos, anchor)), turns)
    return tuple(a + b for a, b in zip(origin, delta))


def uint(value):
    out = bytearray()
    while value >= 128:
        out.append(128 | (value & 127))
        value >>= 7
    out.append(value)
    return out


class Reader(object):
    def __init__(self, data):
        self.data = bytearray(data)
        self.offset = 0

    def integer(self):
        value = 0
        for shift in (0, 7, 14, 21):
            if self.offset >= len(self.data):
                break
            digit = self.data[self.offset]
            self.offset += 1
            value |= (digit & 127) << shift
            if digit < 128:
                return value
        raise ValueError("integer")

    def block(self):
        length = self.integer()
        end = self.offset + length
        if not 1 <= length <= 256 or end > len(self.data):
            raise ValueError("identifier length")
        name = bytes(self.data[self.offset:end]).decode("ascii")
        self.offset = end
        if ":" not in name:
            name = "minecraft:" + name
        if not NAME.match(name):
            raise ValueError("identifier")
        return str(name), self.integer()


def gzip_data(data):
    # A fixed gzip header makes equivalent snapshots produce identical codes.
    comp = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = bytes(data)
    return (b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff" + comp.compress(raw)
            + comp.flush() + struct.pack("<II", zlib.crc32(raw) & 0xffffffff, len(raw)))


def pack(size, anchor, facing, groups):
    header = bytearray(tuple(size) + tuple(anchor) + (facing,))
    header.extend(uint(len(groups)))
    sparse, runs = bytearray(b"S") + header, bytearray(b"R") + header
    for (name, aux), indices in sorted(groups.items()):
        name = name.split(":", 1)[1] if name.startswith("minecraft:") else name
        raw = name.encode("ascii")
        entry = uint(len(raw)) + raw + uint(aux)
        indices = sorted(indices)
        sparse.extend(entry + uint(len(indices)))
        last = -1
        spans = []
        for _, run in groupby(enumerate(indices), lambda pair: pair[1] - pair[0]):
            first = end = next(run)[1]
            sparse.extend(uint(first - last - 1))
            for _, end in run:
                sparse.append(0)
            spans.append((first, end))
            last = end
        runs.extend(entry + uint(len(spans)))
        last = -1
        for first, end in spans:
            runs.extend(uint(first - last - 1) + uint(end - first))
            last = end
    return min((gzip_data(sparse), gzip_data(runs)), key=len)


def share(blob):
    """Standard basE91 over the complete gzip member."""
    output = []
    bits = value = 0
    for byte in bytearray(blob):
        value |= byte << bits
        bits += 8
        if bits > 13:
            width = 13 if (value & 8191) > 88 else 14
            pair = value & ((1 << width) - 1)
            output.extend((BASE91[pair % 91], BASE91[pair // 91]))
            value >>= width
            bits -= width
    if bits:
        output.append(BASE91[value % 91])
        if bits > 7 or value > 90:
            output.append(BASE91[value // 91])
    return "".join(output)


def unshare(code):
    code = as_text(code)
    if not 0 < len(code) <= 500:
        raise ValueError("format")
    raw = bytearray()
    bits = value = 0
    first = None
    for ch in code:
        digit = BASE91_DIGITS.get(ch)
        if digit is None:
            raise ValueError("alphabet")
        if first is None:
            first = digit
            continue
        pair = first + 91 * digit
        first = None
        value |= pair << bits
        bits += 13 if (pair & 8191) > 88 else 14
        while bits >= 8:
            raw.append(value & 255)
            value >>= 8
            bits -= 8
    if first is not None:
        raw.append((value | (first << bits)) & 255)
    blob = bytes(raw)
    if share(blob) != code:
        raise ValueError("padding")
    try:
        return unpack(blob)
    except (zlib.error, struct.error):
        raise ValueError("gzip")


def unpack(blob):
    stream = zlib.decompressobj(31)
    # A sentinel verifies end-of-stream on Python 2 (no decompressobj.eof).
    raw = stream.decompress(blob + b"!", MAX_BYTES + 1)
    if stream.unused_data != b"!" or len(raw) > MAX_BYTES or len(raw) < 9:
        raise ValueError("gzip")
    r = Reader(raw)
    mode = raw[:1]
    size, anchor = tuple(r.data[1:4]), tuple(r.data[4:7])
    facing = r.data[7]
    if (mode not in (b"S", b"R") or facing > 3
            or any(not 0 < n <= cap for n, cap in zip(size, LIMIT))
            or any(a not in (0, n - 1) for a, n in zip(anchor, size))):
        raise ValueError("bounds")
    volume = size[0] * size[1] * size[2]
    r.offset = 8
    count = r.integer()
    if not 1 <= count <= volume:
        raise ValueError("palette")
    groups, used = {}, set()
    for _ in py2_xrange(count):
        key = r.block()
        if key in groups or key[1] > 0xffff:
            raise ValueError("palette entry")
        indices = groups[key] = []
        last = -1
        spans = r.integer()
        if not 1 <= spans <= volume:
            raise ValueError("span count")
        for _ in py2_xrange(spans):
            first = last + 1 + r.integer()
            last = first + (r.integer() if mode == b"R" else 0)
            if last >= volume:
                raise ValueError("index")
            for index in py2_xrange(first, last + 1):
                if index in used:
                    raise ValueError("overlap")
                used.add(index)
                indices.append(index)
    if r.offset != len(raw):
        raise ValueError("trailing bytes")
    return size, anchor, facing, groups
