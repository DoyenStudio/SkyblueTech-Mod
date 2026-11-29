# coding=utf-8
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID

CFG_KEY = "skybluetech:favourite_items"
_saved_favourites = None  # type: list[tuple[str, str, str]] | None
favourite_items = None  # type: list[tuple[str, str, str]]
favourite_items_idauxs = []  # type: list[int]

# TODO: 不支持 item_aux


def AddFavourite(category, item_id, display_item_id):
    # type: (str, str, str) -> bool
    record = (category, item_id, display_item_id)
    saved = _get_saved_favourites()
    if record in saved:
        return False
    saved.append(record)
    _save_favourites(saved)
    return True


def RemoveFavourite(category, item_id, display_item_id):
    # type: (str, str, str) -> bool
    record = (category, item_id, display_item_id)
    saved = _get_saved_favourites()
    if record not in saved:
        return False
    saved.remove(record)
    _save_favourites(saved)
    return True


def _save_favourites(saved):
    config = CF.CreateConfigClient(LEVEL_ID)
    cfg = config.GetConfigData(CFG_KEY, False) or {}
    cfg["favourites"] = saved
    config.SetConfigData(CFG_KEY, cfg, False)
    update()


def _get_saved_favourites():
    global _saved_favourites
    if _saved_favourites is None:
        cfg = CF.CreateConfigClient(LEVEL_ID).GetConfigData(CFG_KEY, False) or {}
        _saved_favourites = _clean_fav_data(cfg.get("favourites", []))
    return _saved_favourites


def GetFavourites():
    # type: () -> list[tuple[str, str, str]]
    if favourite_items is None:
        update()
    return favourite_items


def IsFavourite(category, item_id, display_item_id):
    # type: (str, str, str) -> bool
    return (category, item_id, display_item_id) in _get_saved_favourites()


def update():
    global favourite_items
    visible = []
    id_auxs = []
    item_comp = CF.CreateItem(LEVEL_ID)
    for record in _get_saved_favourites():
        info = item_comp.GetItemBasicInfo(record[2], 0, False)
        if info is None:
            continue
        visible.append(record)
        id_auxs.append(info["id_aux"])
    favourite_items = visible
    favourite_items_idauxs[:] = id_auxs


def _clean_fav_data(data):
    return [
        tuple(record)
        for record in data
        if isinstance(record, (tuple, list))
        and len(record) == 3
        and all(isinstance(value, basestring) for value in record)
    ]
