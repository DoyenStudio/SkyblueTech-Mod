# coding=utf-8
import time
import uuid
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.general import ClientUninitCallback
from ...common.utils import blueprint as bp

CFG_META_KEY = "skybluetech_blueprints_meta"
CFG_BLOBS_KEY = "skybluetech_blueprints_blobs"
IS_GLOBAL = True

_meta_cache = None


def _sanitize_meta_store(raw):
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
            "author": bp.as_utf8(entry.get("author") or ""),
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


def _load_meta_store(force=False):
    global _meta_cache
    if _meta_cache is None or force:
        raw = CF.CreateConfigClient(LEVEL_ID).GetConfigData(CFG_META_KEY, IS_GLOBAL)
        _meta_cache = _sanitize_meta_store(raw)
    return _meta_cache


def _save_meta_store(store):
    ok = CF.CreateConfigClient(LEVEL_ID).SetConfigData(CFG_META_KEY, store, IS_GLOBAL)
    if not ok:
        raise ValueError("写入本地蓝图索引失败")


def _load_blobs_store():
    raw = CF.CreateConfigClient(LEVEL_ID).GetConfigData(CFG_BLOBS_KEY, IS_GLOBAL)
    if not isinstance(raw, dict) or not isinstance(raw.get("blobs"), dict):
        return {"version": 1, "blobs": {}}
    blobs = {}
    for k, v in raw["blobs"].items():
        if isinstance(v, (str, bp.py2_unicode)) and v:
            blobs[bp.as_utf8(k)] = bp.as_utf8(v)
    return {"version": 1, "blobs": blobs}


def _save_blobs_store(store):
    ok = CF.CreateConfigClient(LEVEL_ID).SetConfigData(CFG_BLOBS_KEY, store, IS_GLOBAL)
    if not ok:
        raise ValueError("写入本地蓝图数据失败")


def list_local(force=False):
    store = _load_meta_store(force=force)
    entries = store["entries"]
    return [dict(entries[bp_id]) for bp_id in store["order"] if bp_id in entries]


def get_local_entry(bp_id):
    store = _load_meta_store()
    entry = store["entries"].get(bp.as_utf8(bp_id))
    return dict(entry) if entry is not None else None


def get_local_blob(bp_id):
    blobs = _load_blobs_store()["blobs"]
    return blobs.get(bp.as_utf8(bp_id))


def has_hash(bhash):
    if not bhash:
        return False
    target = bp.as_utf8(bhash)
    store = _load_meta_store()
    for entry in store["entries"].values():
        if entry.get("hash") == target:
            return True
    return False


def save_local(name, b64_blob, meta=None):
    blob, snapshot = bp.decode_snapshot(b64_blob)
    normalized_b64 = bp.encode_blob(blob)
    store = _load_meta_store()
    if len(store["entries"]) >= bp.LOCAL_MAX_ENTRIES:
        raise ValueError("本地蓝图数量已达上限（%d）" % bp.LOCAL_MAX_ENTRIES)

    summary = bp.summarize_snapshot(snapshot)
    info = meta if isinstance(meta, dict) else {}
    preview_items = info.get("preview_items")
    if not isinstance(preview_items, (list, tuple)) or not preview_items:
        preview_items = summary["top_blocks"]
    else:
        preview_items = [
            [bp.as_utf8(pair[0]), int(pair[1] or 0)]
            for pair in preview_items[:5]
            if isinstance(pair, (list, tuple)) and len(pair) >= 2
        ]

    bp_id = "loc_%d_%s" % (int(time.time() * 1000), uuid.uuid4().hex[:6])
    size = summary["size"]
    default_name = "蓝图_" + bp.format_size_label(size)
    entry = {
        "id": bp_id,
        "name": bp.normalize_name(name, default=default_name),
        "author": bp.as_utf8(info.get("author") or ""),
        "size": size,
        "blocks": int(info.get("blocks") or summary["blocks"]),
        "material_types": int(info.get("material_types") or summary["material_types"]),
        "preview_items": preview_items,
        "hash": bp.blob_hash(blob),
        "byte_size": len(blob),
        "created_at": int(time.time()),
    }

    blobs_store = _load_blobs_store()
    blobs_store["blobs"][bp_id] = normalized_b64
    _save_blobs_store(blobs_store)

    store["entries"][bp_id] = entry
    store["order"].insert(0, bp_id)
    _save_meta_store(store)
    return dict(entry)


def rename_local(bp_id, new_name):
    str_id = bp.as_utf8(bp_id)
    store = _load_meta_store()
    entry = store["entries"].get(str_id)
    if entry is None:
        raise ValueError("本地蓝图不存在")
    entry["name"] = bp.normalize_name(new_name, default=entry["name"])
    _save_meta_store(store)
    return dict(entry)


def delete_local(bp_id):
    str_id = bp.as_utf8(bp_id)
    store = _load_meta_store()
    entry = store["entries"].pop(str_id, None)
    if entry is None:
        raise ValueError("本地蓝图不存在")
    store["order"] = [item_id for item_id in store["order"] if item_id != str_id]
    _save_meta_store(store)

    blobs_store = _load_blobs_store()
    if str_id in blobs_store["blobs"]:
        blobs_store["blobs"].pop(str_id, None)
        _save_blobs_store(blobs_store)
    return dict(entry)


@ClientUninitCallback()
def _on_client_uninit():
    global _meta_cache
    _meta_cache = None
