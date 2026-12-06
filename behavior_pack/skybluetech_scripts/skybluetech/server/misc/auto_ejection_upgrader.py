# coding=utf-8
from copy import deepcopy
from mod.server.extraServerApi import GetMinecraftEnum

from skybluetech_scripts.tooldelta.srv import CF
from skybluetech_scripts.tooldelta.define import Item
from skybluetech_scripts.tooldelta.events.server import (
    PushUIRequest,
    ServerItemTryUseEvent,
    ServerItemUseOnEvent,
)
from skybluetech_scripts.tooldelta.extensions.rate_limiter import PlayerRateLimiter
from skybluetech_scripts.tooldelta.utils import nbt
from skybluetech_scripts.skybluetech.common.define.id_enum.items import Upgraders
from skybluetech_scripts.skybluetech.common.events.misc.auto_ejection_upgrader import (
    AutoEjectionUpgraderSettingsUpload,
)
from skybluetech_scripts.skybluetech.common.misc.auto_ejection_upgrader import (
    ALL_EJECTION_FACES,
    FormatAutoEjectionLore,
    IsValidAutoEjectionMask,
    K_LORE_AUTO_EJECT,
    K_UD_EJECT_MASK,
    K_UI_EJECT_MASK,
    ReadAutoEjectionMask,
    SCREEN_NAME,
)

limiter = PlayerRateLimiter(0.5)
AUTO_EJECTION_UPGRADERS = frozenset((
    Upgraders.GENERIC_AUTO_EJECTION,
    Upgraders.GENERIC_AUTO_EJECTION_FLUID,
))


def _get_lore_index(lore_pos_map):
    # type: (dict) -> int
    raw = lore_pos_map.get(K_LORE_AUTO_EJECT)
    if raw is None:
        return -1
    val = raw.get("__value__") if isinstance(raw, dict) else raw
    return val if type(val) is int else -1


def _apply_auto_ejection_mask(item, mask):
    # type: (Item, int) -> None
    ud = deepcopy(item.userData) if item.userData else {}
    if mask == ALL_EJECTION_FACES:
        ud.pop(K_UD_EJECT_MASK, None)
        lore_pos_map = ud.get("lore_pos")
        if isinstance(lore_pos_map, dict):
            idx = _get_lore_index(lore_pos_map)
            lore_pos_map.pop(K_LORE_AUTO_EJECT, None)
            display = ud.get("display")
            if isinstance(display, dict):
                lores = display.get("Lore")
                if isinstance(lores, list) and 0 <= idx < len(lores):
                    lores.pop(idx)
                    for key, raw_pos in lore_pos_map.items():
                        pos = raw_pos.get("__value__") if isinstance(raw_pos, dict) else raw_pos
                        if type(pos) is int and pos > idx:
                            lore_pos_map[key] = nbt.Int(pos - 1)
                    if not lores:
                        display.pop("Lore", None)
                if not display:
                    ud.pop("display", None)
            if not lore_pos_map:
                ud.pop("lore_pos", None)
    else:
        ud[K_UD_EJECT_MASK] = nbt.Int(mask)
        lore_text = FormatAutoEjectionLore(mask)
        display = ud.setdefault("display", {})
        lores = display.setdefault("Lore", [])
        lore_pos_map = ud.setdefault("lore_pos", {})
        idx = _get_lore_index(lore_pos_map)
        if 0 <= idx < len(lores):
            lores[idx] = nbt.String(lore_text)
        else:
            lore_pos_map[K_LORE_AUTO_EJECT] = nbt.Int(len(lores))
            lores.append(nbt.String(lore_text))

    if ud:
        item.userData = ud
    else:
        item.userData = None
        item._orig.pop("userData", None)


def _try_open_settings_ui(player_id, item):
    # type: (str, Item) -> bool
    if (
        item.id not in AUTO_EJECTION_UPGRADERS
        or not CF.CreatePlayer(player_id).isSneaking()
        or not limiter.record(player_id)
    ):
        return False
    mask = ReadAutoEjectionMask(item.userData)
    PushUIRequest(
        SCREEN_NAME,
        params={K_UI_EJECT_MASK: mask},
    ).send(player_id)
    return True


@ServerItemTryUseEvent.ListenWithUserData()
def on_item_try_use(event):
    # type: (ServerItemTryUseEvent) -> None
    if _try_open_settings_ui(event.playerId, event.item):
        event.cancel()


@ServerItemUseOnEvent.ListenWithUserData()
def on_item_use_on(event):
    # type: (ServerItemUseOnEvent) -> None
    if _try_open_settings_ui(event.entityId, event.item):
        event.cancel()


@AutoEjectionUpgraderSettingsUpload.Listen()
def on_settings_upload(event):
    # type: (AutoEjectionUpgraderSettingsUpload) -> None
    if not IsValidAutoEjectionMask(event.mask):
        print("[Warning] AutoEjectionUpgraderSettingsUpload: recv invalid mask")
        return
    raw_item = CF.CreateItem(event.player_id).GetPlayerItem(
        GetMinecraftEnum().ItemPosType.CARRIED,
        0,
        True,
    )
    mainhand_item = Item.from_dict(raw_item) if raw_item is not None else None
    if mainhand_item is None or mainhand_item.id not in AUTO_EJECTION_UPGRADERS:
        return
    _apply_auto_ejection_mask(mainhand_item, event.mask)
    CF.CreateItem(event.player_id).SpawnItemToPlayerCarried(
        mainhand_item.marshal(), event.player_id
    )
