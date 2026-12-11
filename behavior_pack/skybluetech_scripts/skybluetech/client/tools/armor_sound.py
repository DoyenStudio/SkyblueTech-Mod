# coding=utf-8
import time

from skybluetech_scripts.tooldelta.events.client import PlaySoundClientEvent

from ...common.events.misc.armor_sound import SuppressArmorEquipSoundEvent

# 防止未消耗的屏蔽计数残留, 误吞玩家后续手动穿脱盔甲的音效
_SUPPRESS_TTL = 1.0
_MAX_SUPPRESS_COUNT = 8

_suppress_count = 0
_suppress_expire_at = 0.0


def _is_armor_equip_sound(sound_name):
    # type: (str) -> bool
    return sound_name.startswith("armor.equip_") and sound_name != "armor.equip_wolf"


@SuppressArmorEquipSoundEvent.Listen()
def onSuppressArmorEquipSound(event):
    # type: (SuppressArmorEquipSoundEvent) -> None
    global _suppress_count, _suppress_expire_at
    if event.count <= 0:
        return
    now = time.time()
    if now > _suppress_expire_at:
        _suppress_count = 0
    _suppress_count = min(_suppress_count + event.count, _MAX_SUPPRESS_COUNT)
    _suppress_expire_at = now + _SUPPRESS_TTL


@PlaySoundClientEvent.Listen()
def onPlaySound(event):
    # type: (PlaySoundClientEvent) -> None
    global _suppress_count
    if _suppress_count <= 0:
        return
    if time.time() > _suppress_expire_at:
        _suppress_count = 0
        return
    if _is_armor_equip_sound(event.soundName):
        event.cancel()
        _suppress_count -= 1
