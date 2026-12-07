# coding=utf-8
import time
import uuid
from mod.server.extraServerApi import GetPlayerList
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.general import ServerUninitCallback
from skybluetech_scripts.tooldelta.events.server.world import DelServerPlayerEvent
from skybluetech_scripts.tooldelta.extensions.rate_limiter import PlayerRateLimiter
from .....common.utils import blueprint as bp
from .....common.events.machinery.blueprint import (
    BlueprintLibraryReq,
    BlueprintLibraryResp,
)
from .layout import read_layout

KEY_PUBLIC_INDEX = "skybluetech:blueprints_public_index"
KEY_PUBLIC_BLOB_PREFIX = "skybluetech:bp_pub_"
STORAGE_CHUNK_SIZE = 16000

_index_cache = None
_upload_assembler = bp.ChunkAssembler(max_pending=4, ttl=20.0)
_mutate_limiter = PlayerRateLimiter(0.35)
_watchers_getter = None


def set_watchers_getter(getter):
    global _watchers_getter
    _watchers_getter = getter


def is_player_op(player_id):
    try:
        return CF.CreatePlayer(player_id).GetPlayerOperation() == 2
    except Exception:
        return False


def get_player_name(player_id):
    try:
        name = CF.CreateName(player_id).GetName()
    except Exception:
        name = None
    return bp.as_utf8(name) if name else "未知玩家"


def _sanitize_index(raw):
    if not isinstance(raw, dict):
        return {"version": 1, "order": [], "entries": {}}
    raw_entries = raw.get("entries")
    if not isinstance(raw_entries, dict):
        return {"version": 1, "order": [], "entries": {}}
    entries = {}
    for bp_id, entry in raw_entries.items():
        if not isinstance(entry, dict):
            continue
        str_id = bp.as_utf8(bp_id)
        if not str_id:
            continue
        size = entry.get("size")
        if not isinstance(size, (list, tuple)) or len(size) != 3:
            size = [1, 1, 1]
        raw_preview = entry.get("preview_items") or []
        preview_items = []
        if isinstance(raw_preview, (list, tuple)):
            for pair in raw_preview[:5]:
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    preview_items.append([bp.as_utf8(pair[0]), int(pair[1] or 0)])
        entries[str_id] = {
            "id": str_id,
            "name": bp.normalize_name(entry.get("name"), default="未命名蓝图"),
            "author": bp.as_utf8(entry.get("author") or "未知玩家"),
            "author_id": bp.as_utf8(entry.get("author_id") or ""),
            "size": [int(size[0]), int(size[1]), int(size[2])],
            "blocks": int(entry.get("blocks") or 0),
            "material_types": int(entry.get("material_types") or 0),
            "preview_items": preview_items,
            "hash": bp.as_utf8(entry.get("hash") or ""),
            "byte_size": int(entry.get("byte_size") or 0),
            "created_at": int(entry.get("created_at") or 0),
        }
    raw_order = raw.get("order") or []
    order = []
    seen = set()
    if isinstance(raw_order, (list, tuple)):
        for bp_id in raw_order:
            str_id = bp.as_utf8(bp_id)
            if str_id in entries and str_id not in seen:
                order.append(str_id)
                seen.add(str_id)
    for str_id in entries:
        if str_id not in seen:
            order.append(str_id)
    return {"version": 1, "order": order, "entries": entries}


def _load_index():
    global _index_cache
    if _index_cache is None:
        raw = CF.CreateExtraData(LEVEL_ID).GetExtraData(KEY_PUBLIC_INDEX)
        _index_cache = _sanitize_index(raw)
    return _index_cache


def _save_index(index, auto_save=True):
    CF.CreateExtraData(LEVEL_ID).SetExtraData(KEY_PUBLIC_INDEX, index, auto_save)


def list_entries():
    index = _load_index()
    entries = index["entries"]
    return [dict(entries[bp_id]) for bp_id in index["order"] if bp_id in entries]


def get_entry(bp_id):
    index = _load_index()
    entry = index["entries"].get(bp.as_utf8(bp_id))
    return dict(entry) if entry is not None else None


def get_blob(bp_id):
    str_id = bp.as_utf8(bp_id)
    entry = get_entry(str_id)
    if entry is None:
        raise ValueError("公开蓝图不存在或已被删除")
    raw = CF.CreateExtraData(LEVEL_ID).GetExtraData(KEY_PUBLIC_BLOB_PREFIX + str_id)
    if isinstance(raw, (list, tuple)):
        b64 = "".join(bp.as_utf8(part) for part in raw)
    elif isinstance(raw, (str, bp.py2_unicode)):
        b64 = bp.as_utf8(raw)
    else:
        raise ValueError("公开蓝图数据损坏")
    blob, snapshot = bp.decode_snapshot(b64)
    return entry, blob, b64, snapshot


def top_preview_items(counts):
    ordered = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0][0], pair[0][1]))
    return [[name, int(aux)] for (name, aux), _ in ordered[:5]]


def publish_blueprint(player_id, name, blob, snapshot=None, layout=None):
    raw_blob = bytes(blob)
    if not 0 < len(raw_blob) <= bp.MAX_BLOB_BYTES:
        raise ValueError("蓝图体积超过上限（最大 %d KB）" % (bp.MAX_BLOB_BYTES // 1024))
    if snapshot is None:
        snapshot = bp.unpack(raw_blob)
    if layout is None:
        try:
            raw_blob, snapshot, layout = read_layout(raw_blob, (0, 0, 0), snapshot[2], snapshot)
        except ValueError as error:
            detail = str(error)
            raise ValueError("蓝图包含不支持的方块" + ("：" + detail if detail else ""))
    index = _load_index()
    if len(index["entries"]) >= bp.PUBLIC_MAX_ENTRIES:
        raise ValueError("本存档公开蓝图数量已达上限（%d）" % bp.PUBLIC_MAX_ENTRIES)

    b64 = bp.encode_blob(raw_blob)
    bp_id = "pub_%d_%s" % (int(time.time() * 1000), uuid.uuid4().hex[:6])
    size = snapshot[0]
    default_name = "蓝图_" + bp.format_size_label(size)
    entry = {
        "id": bp_id,
        "name": bp.normalize_name(name, default=default_name),
        "author": get_player_name(player_id),
        "author_id": bp.as_utf8(player_id),
        "size": [int(size[0]), int(size[1]), int(size[2])],
        "blocks": int(sum(len(v) for v in snapshot[3].values())),
        "material_types": len(layout.counts),
        "preview_items": top_preview_items(layout.counts),
        "hash": bp.blob_hash(raw_blob),
        "byte_size": len(raw_blob),
        "created_at": int(time.time()),
    }

    ex = CF.CreateExtraData(LEVEL_ID)
    ex.SetExtraData(KEY_PUBLIC_BLOB_PREFIX + bp_id, bp.split_chunks(b64, STORAGE_CHUNK_SIZE), False)
    index["entries"][bp_id] = entry
    index["order"].insert(0, bp_id)
    ex.SetExtraData(KEY_PUBLIC_INDEX, index, False)
    ex.SaveExtraData()
    notify_public_changed(exclude_player=player_id)
    return dict(entry)


def delete_blueprint(player_id, bp_id):
    str_id = bp.as_utf8(bp_id)
    index = _load_index()
    entry = index["entries"].get(str_id)
    if entry is None:
        raise ValueError("公开蓝图不存在或已被删除")
    if entry["author_id"] != bp.as_utf8(player_id) and not is_player_op(player_id):
        raise ValueError("仅上传者或管理员可删除此公开蓝图")

    index["entries"].pop(str_id, None)
    index["order"] = [item_id for item_id in index["order"] if item_id != str_id]
    ex = CF.CreateExtraData(LEVEL_ID)
    ex.CleanExtraData(KEY_PUBLIC_BLOB_PREFIX + str_id)
    ex.SetExtraData(KEY_PUBLIC_INDEX, index, False)
    ex.SaveExtraData()
    notify_public_changed(exclude_player=player_id)
    return entry


def build_list_payload(player_id):
    return {
        "items": list_entries(),
        "player_id": bp.as_utf8(player_id),
        "is_op": is_player_op(player_id),
    }


def notify_public_changed(exclude_player=None):
    online = set(GetPlayerList() or ())
    targets = []
    if _watchers_getter is not None:
        for player in _watchers_getter():
            if player in online and player != exclude_player:
                targets.append(player)
    if targets:
        BlueprintLibraryResp("dirty", {}).sendMulti(targets)


def send_public_list(player_id):
    BlueprintLibraryResp("list", build_list_payload(player_id)).send(player_id)


def _send_error(player_id, message):
    BlueprintLibraryResp("error", {"message": bp.as_utf8(message)}).send(player_id)


@BlueprintLibraryReq.Listen()
def on_library_req(event):
    player_id = event.player_id
    action = event.action
    payload = event.payload if isinstance(event.payload, dict) else {}

    if action == "list":
        send_public_list(player_id)
        return

    if action == "upload":
        try:
            b64, meta = _upload_assembler.feed(
                player_id,
                payload.get("tx_id"),
                payload.get("index"),
                payload.get("total"),
                payload.get("chunk"),
                payload.get("meta"),
            )
        except ValueError:
            _send_error(player_id, "上传分片校验失败")
            return
        if b64 is None:
            return
        if not _mutate_limiter.record(player_id):
            _send_error(player_id, "操作过于频繁，请稍候")
            return
        try:
            blob, snapshot = bp.decode_snapshot(b64)
            name = (meta or {}).get("name") if isinstance(meta, dict) else ""
            entry = publish_blueprint(player_id, name, blob, snapshot=snapshot)
        except ValueError as error:
            _send_error(player_id, str(error))
            return
        resp = build_list_payload(player_id)
        resp["entry"] = entry
        BlueprintLibraryResp("upload_ok", resp).send(player_id)
        return

    if action == "download":
        bp_id = payload.get("id")
        if not bp_id:
            _send_error(player_id, "未指定蓝图")
            return
        try:
            entry, _, b64, _ = get_blob(bp_id)
        except ValueError as error:
            _send_error(player_id, str(error))
            return
        chunks = bp.split_chunks(b64, bp.NET_CHUNK_SIZE)
        tx_id = "dl_%s_%d" % (entry["id"], int(time.time() * 1000) & 0xffff)
        total = len(chunks)
        for index, chunk in enumerate(chunks):
            BlueprintLibraryResp(
                "download_chunk",
                {
                    "tx_id": tx_id,
                    "index": index,
                    "total": total,
                    "chunk": chunk,
                    "entry": entry if index == 0 else None,
                },
            ).send(player_id)
        return

    if action == "delete":
        if not _mutate_limiter.record(player_id):
            _send_error(player_id, "操作过于频繁，请稍候")
            return
        bp_id = payload.get("id")
        if not bp_id:
            _send_error(player_id, "未指定蓝图")
            return
        try:
            deleted = delete_blueprint(player_id, bp_id)
        except ValueError as error:
            _send_error(player_id, str(error))
            return
        resp = build_list_payload(player_id)
        resp["deleted_name"] = deleted["name"]
        BlueprintLibraryResp("delete_ok", resp).send(player_id)


@DelServerPlayerEvent.Listen()
def _on_player_leave(event):
    _upload_assembler.drop_owner(event.id)


@ServerUninitCallback()
def _on_server_uninit():
    global _index_cache
    _index_cache = None
    _upload_assembler.clear()
