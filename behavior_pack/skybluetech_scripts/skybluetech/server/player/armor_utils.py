# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF

from ...common.events.misc.armor_sound import SuppressArmorEquipSoundEvent

if 0 > 1:
    from skybluetech_scripts.tooldelta.define import Item

_armor_pos = None  # type: int | None


def _get_armor_pos():
    # type: () -> int
    global _armor_pos
    if _armor_pos is None:
        from mod.server.extraServerApi import GetMinecraftEnum

        _armor_pos = GetMinecraftEnum().ItemPosType.ARMOR
    return _armor_pos


def SetPlayerItemsSuppressArmorSound(player_id, items):
    # type: (str, dict[tuple[int, int], Item]) -> None
    """回写玩家槽位物品; 若包含护甲槽位, 先通知客户端屏蔽对应的重穿戴音效。"""
    if not items:
        return
    armor_pos = _get_armor_pos()
    armor_count = 0
    raw_items = {}
    for key, item in items.items():
        if key[0] == armor_pos:
            armor_count += 1
        raw_items[key] = item.marshal()
    if armor_count > 0:
        SuppressArmorEquipSoundEvent(armor_count).send(player_id)
    CF.CreateItem(player_id).SetPlayerAllItems(raw_items)
