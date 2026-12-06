# coding=utf-8
import random

from mod.server.extraServerApi import GetMinecraftEnum
from skybluetech_scripts.tooldelta.define.item import Item
from skybluetech_scripts.tooldelta.extensions.entity_utils_server import (
    GetEntityDimension,
    GetEntityPosition,
    GetOnlinePlayers,
)
from skybluetech_scripts.tooldelta.extensions.rate_limiter import PlayerRateLimiter
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.utils import nbt

from ...common.define.id_enum.fluids import (
    Acid,
    Chemical,
    ExtremeHotFluid,
    Gas,
    HotFluid,
)
from ...common.events.misc.glass_tube import GlassTubeInteractFeedbackEvent

GLASS_TUBE_TAG = "skybluetech:glass_tube"
"玻璃试管物品 tag"
GLASS_TUBE_MAX_VOLUME = 500.0
"玻璃试管最大可存流体容积 (mB)"
GLASS_TUBE_INTERACT_COOLDOWN = 0.2
"玻璃试管交互冷却 (秒), 防止单次点击连续触发装入并立即倒回"
GLASS_TUBE_SOUND_RANGE = 16.0
"玻璃试管交互音效广播距离 (格)"

TUBE_ACTION_FILL = "fill"
TUBE_ACTION_EMPTY = "empty"

# TODO: 应在流体枚举处编写一个无法用试管提取的流体的枚举类

K_GT_FLUID_ID = "gt_fluid_id"
"玻璃试管 userData 中存储的流体 ID"
K_GT_VOLUME = "gt_volume"
"玻璃试管 userData 中存储的流体体积"

_EXTRA_GAS_FLUIDS = frozenset((Acid.HYDROGEN_CHLORIDE, Acid.SO3))
_EXTRA_MOLTEN_FLUIDS = frozenset((Chemical.MOLTEN_MGCL2,))
_ItemPosType = GetMinecraftEnum().ItemPosType
_interact_limiter = PlayerRateLimiter(GLASS_TUBE_INTERACT_COOLDOWN)


def IsGlassTube(item):
    # type: (Item) -> bool
    "物品是否为玻璃试管。"
    if item is None:
        return False
    return GLASS_TUBE_TAG in item.GetBasicInfo().tags


def CanUseGlassTube(player_id):
    # type: (str) -> bool
    "检查并记录玻璃试管交互冷却。"
    return _interact_limiter.record(player_id)


def GetTubeContent(item):
    # type: (Item) -> tuple[str | None, float]
    """
    读取玻璃试管内存储的流体。

    Returns:
        tuple[str | None, float]: 流体 ID (空试管为 None), 流体体积
    """
    ud = item.userData
    if not ud:
        return None, 0.0
    fluid_id = nbt.GetValueWithDefault(ud, K_GT_FLUID_ID, None)
    volume = nbt.GetValueWithDefault(ud, K_GT_VOLUME, 0.0) or 0.0
    if not fluid_id or volume <= 0:
        return None, 0.0
    return fluid_id, volume


def ApplyTubeContent(player_id, item, fluid_id, volume):
    # type: (str, Item, str | None, float) -> None
    """
    将流体内容写回玻璃试管物品的 userData, 并刷新玩家手持物品。
    """
    ud = item.userData or {}
    if not fluid_id or volume <= 0:
        ud[K_GT_FLUID_ID] = nbt.String("")
        ud[K_GT_VOLUME] = nbt.Float(0.0)
        lore = "§r§7空 §80 / %d mB" % int(GLASS_TUBE_MAX_VOLUME)
    else:
        ud[K_GT_FLUID_ID] = nbt.String(fluid_id)
        ud[K_GT_VOLUME] = nbt.Float(volume)
        lore = "§r§b%s §a%s §7/ %d mB" % (
            _GetFluidName(fluid_id),
            _FormatVolume(volume),
            int(GLASS_TUBE_MAX_VOLUME),
        )
    ud["display"] = {"Lore": [nbt.String(lore)]}
    item.userData = ud
    CF.CreateItem(player_id).SetPlayerAllItems(
        {key: item.marshal() for key, item in ({(_ItemPosType.CARRIED, 0): item}).items()},
    )


def PlayTubeInteractFeedback(
    player_id,
    dim,
    pos,
    action,
    fluid_id,
    moved_volume,
    tube_volume,
):
    # type: (str, int, tuple[float, float, float], str, str, float, float) -> None
    """向操作者及附近玩家播放试管装入/倒入的音效与操作反馈。"""
    sound_name, volume, pitch = _ResolveTubeSound(action, fluid_id, tube_volume)
    tip_message = _BuildInteractTip(action, fluid_id, moved_volume, tube_volume)
    _SendFluidInteractFeedback(
        player_id, dim, pos, sound_name, volume, pitch, tip_message
    )


def PlayBucketInteractFeedback(player_id, dim, pos, action, fluid_id):
    # type: (str, int, tuple[float, float, float], str, str) -> None
    """向操作者及附近玩家播放桶舀出/倒入的音效与挥手反馈。"""
    sound_name, volume, pitch = _ResolveBucketSound(action, fluid_id)
    _SendFluidInteractFeedback(player_id, dim, pos, sound_name, volume, pitch, "")


def _SendFluidInteractFeedback(
    player_id, dim, pos, sound_name, volume, pitch, tip_message
):
    # type: (str, int, tuple[float, float, float], str, float, float, str) -> None
    event = GlassTubeInteractFeedbackEvent(
        dim=dim,
        x=pos[0],
        y=pos[1],
        z=pos[2],
        sound_name=sound_name,
        volume=volume,
        pitch=pitch,
        actor_id=player_id,
        tip_message=tip_message,
    )
    event.sendMulti(_GetSoundRecipients(player_id, dim, pos))


def _IsGasFluid(fluid_id):
    # type: (str) -> bool
    return fluid_id in Gas.all_sub() or fluid_id in _EXTRA_GAS_FLUIDS


def _IsHotOrMoltenFluid(fluid_id):
    # type: (str) -> bool
    return (
        fluid_id in HotFluid.all_sub()
        or fluid_id in ExtremeHotFluid.all_sub()
        or fluid_id in _EXTRA_MOLTEN_FLUIDS
    )


def _ResolveBucketSound(action, fluid_id):
    # type: (str, str) -> tuple[str, float, float]
    if _IsGasFluid(fluid_id):
        if action == TUBE_ACTION_FILL:
            return "bottle.dragonbreath", 0.8, 0.9 + random.uniform(-0.04, 0.04)
        return "random.fizz", 0.4, 1.55 + random.uniform(-0.08, 0.08)
    if _IsHotOrMoltenFluid(fluid_id):
        if action == TUBE_ACTION_FILL:
            return "bucket.fill_lava", 1.0, 1.0 + random.uniform(-0.04, 0.04)
        return "bucket.empty_lava", 1.0, 1.0 + random.uniform(-0.04, 0.04)
    if action == TUBE_ACTION_FILL:
        return "bucket.fill_water", 1.0, 1.0 + random.uniform(-0.04, 0.04)
    return "bucket.empty_water", 1.0, 1.0 + random.uniform(-0.04, 0.04)


def _ResolveTubeSound(action, fluid_id, tube_volume):
    # type: (str, str, float) -> tuple[str, float, float]
    fill_ratio = max(0.0, min(1.0, tube_volume / GLASS_TUBE_MAX_VOLUME))
    if _IsGasFluid(fluid_id):
        if action == TUBE_ACTION_FILL:
            return (
                "bottle.dragonbreath",
                0.75,
                1.0 + 0.16 * fill_ratio + random.uniform(-0.04, 0.04),
            )
        return (
            "random.fizz",
            0.35,
            1.7 + 0.15 * (1.0 - fill_ratio) + random.uniform(-0.08, 0.08),
        )
    if _IsHotOrMoltenFluid(fluid_id):
        if action == TUBE_ACTION_FILL:
            return (
                "bucket.fill_lava",
                0.75,
                1.2 + 0.16 * fill_ratio + random.uniform(-0.04, 0.04),
            )
        return (
            "bucket.empty_lava",
            0.75,
            1.15 + 0.12 * fill_ratio + random.uniform(-0.04, 0.04),
        )
    if action == TUBE_ACTION_FILL:
        return (
            "bottle.fill",
            0.9,
            0.94 + 0.18 * fill_ratio + random.uniform(-0.04, 0.04),
        )
    return (
        "bottle.empty",
        0.9,
        0.92 + 0.14 * fill_ratio + random.uniform(-0.04, 0.04),
    )


def _BuildInteractTip(action, fluid_id, moved_volume, tube_volume):
    # type: (str, str, float, float) -> str
    fluid_name = _GetFluidName(fluid_id)
    moved_text = _FormatVolume(moved_volume)
    max_text = "%d" % int(GLASS_TUBE_MAX_VOLUME)
    if action == TUBE_ACTION_FILL:
        return "§7装入 §b%s §a+%s mB §8(%s / %s mB)" % (
            fluid_name,
            moved_text,
            _FormatVolume(tube_volume),
            max_text,
        )
    if tube_volume <= 0:
        return "§7倒入 §b%s §e-%s mB §8(空)" % (fluid_name, moved_text)
    return "§7倒入 §b%s §e-%s mB §8(%s / %s mB)" % (
        fluid_name,
        moved_text,
        _FormatVolume(tube_volume),
        max_text,
    )


def _GetSoundRecipients(actor_id, dim, pos):
    # type: (str, int, tuple[float, float, float]) -> list[str]
    recipients = [actor_id]
    range_sq = GLASS_TUBE_SOUND_RANGE * GLASS_TUBE_SOUND_RANGE
    for pid in GetOnlinePlayers():
        if pid == actor_id or GetEntityDimension(pid) != dim:
            continue
        ppos = GetEntityPosition(pid)
        if ppos is not None and sum((a - b) ** 2 for a, b in zip(ppos, pos)) <= range_sq:
            recipients.append(pid)
    return recipients


def _FormatVolume(volume):
    # type: (float) -> str
    if 0.0 < volume < 1.0:
        return "%.1f" % volume
    return "%d" % int(round(volume))


def _GetFluidName(fluid_id):
    # type: (str) -> str
    if CF.CreateGame(LEVEL_ID).LookupItemByName(fluid_id):
        return Item(fluid_id).GetBasicInfo().itemName
    return fluid_id
