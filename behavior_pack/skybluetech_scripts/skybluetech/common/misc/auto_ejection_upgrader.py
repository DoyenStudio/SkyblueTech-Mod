# coding=utf-8
from skybluetech_scripts.tooldelta.extensions.facing_utils import (
    FacingStrEnum,
    RelativeFacingStrEnum,
    get_absolute_facing_by_facing_direction,
)
from skybluetech_scripts.skybluetech.common.define.facing import FACING_EN2NUM

SCREEN_NAME = "AutoEjectionSettingsUI.main"
K_UD_EJECT_MASK = "st:auto_eject_mask"
K_UI_EJECT_MASK = "mask"
K_LORE_AUTO_EJECT = "auto_eject_faces"

# 6-bit 掩码按 FACING_DXYZ 索引排列:
# 0=下, 1=上, 2=后/北, 3=前/南, 4=左/西, 5=右/东
ALL_EJECTION_FACES = 0b111111

BIT_TO_RELATIVE_FACING = (
    RelativeFacingStrEnum.DOWN,
    RelativeFacingStrEnum.TOP,
    RelativeFacingStrEnum.BACK,
    RelativeFacingStrEnum.FRONT,
    RelativeFacingStrEnum.LEFT,
    RelativeFacingStrEnum.RIGHT,
)

INDIRECTIONAL_BIT_TO_FACE = (0, 1, 2, 3, 4, 5)

DIRECTION_BIT_TO_FACE = {
    facing: tuple(
        FACING_EN2NUM[get_absolute_facing_by_facing_direction(facing, rel)]
        for rel in BIT_TO_RELATIVE_FACING
    )
    for facing in (
        FacingStrEnum.NORTH,
        FacingStrEnum.SOUTH,
        FacingStrEnum.WEST,
        FacingStrEnum.EAST,
        FacingStrEnum.UP,
        FacingStrEnum.DOWN,
    )
}

EJECTION_FACE_BUTTONS = (
    (1, "top_btn", "上"),
    (4, "left_btn", "左/西"),
    (3, "front_btn", "前/南"),
    (5, "right_btn", "右/东"),
    (2, "back_btn", "后/北"),
    (0, "bottom_btn", "下"),
)

EJECTION_DISPLAY_LABELS = (
    (1, "上"),
    (0, "下"),
    (3, "前/南"),
    (2, "后/北"),
    (4, "左/西"),
    (5, "右/东"),
)


def IsValidAutoEjectionMask(mask):
    # type: (object) -> bool
    return type(mask) is int and 0 <= mask <= ALL_EJECTION_FACES


def ReadAutoEjectionMask(user_data):
    # type: (dict | None) -> int
    if not user_data:
        return ALL_EJECTION_FACES
    raw = user_data.get(K_UD_EJECT_MASK)
    if raw is None:
        return ALL_EJECTION_FACES
    value = raw.get("__value__") if isinstance(raw, dict) else raw
    if IsValidAutoEjectionMask(value):
        return value
    return ALL_EJECTION_FACES


def ResolveBitToFaceMap(states):
    # type: (dict | None) -> tuple[int, int, int, int, int, int]
    if states:
        facing = states.get("minecraft:facing_direction")
        if facing in DIRECTION_BIT_TO_FACE:
            return DIRECTION_BIT_TO_FACE[facing]
        cardinal = states.get("minecraft:cardinal_direction")
        if cardinal in DIRECTION_BIT_TO_FACE:
            return DIRECTION_BIT_TO_FACE[cardinal]
    return INDIRECTIONAL_BIT_TO_FACE


def FormatAutoEjectionLore(mask):
    # type: (int) -> str
    if mask == 0:
        return "§r§7弹出面: §c禁用"
    if mask == ALL_EJECTION_FACES:
        return "§r§7弹出面: §a全部"
    labels = [
        label for bit, label in EJECTION_DISPLAY_LABELS if mask & (1 << bit)
    ]
    return "§r§7弹出面: §a" + " ".join(labels)
