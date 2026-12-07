# coding=utf-8

STORE_RF_MAX = 16000

# 果实不在植株本体上的作物（如南瓜苗、西瓜苗），不作为作物判定
FRUITLESS_CROPS = {
    "minecraft:pumpkin_stem",
    "minecraft:melon_stem",
}

# 原版带 growth 状态的作物成熟时的 growth 上限
# 其余带 growth 状态的方块一律按 growth=7 处理
COMMON_CROP_MAX_GROWTH = {
    "minecraft:wheat": 7,
    "minecraft:potatoes": 7,
    "minecraft:carrots": 7,
    "minecraft:beetroot": 7,
    "minecraft:sweet_berry_bush": 3,
    "minecraft:torchflower_crop": 1,
    "minecraft:pitcher_crop": 7,
}

FULL_BLOCK_CROPS = {
    "minecraft:melon_block",
    "minecraft:pumpkin",
}

# 使用 age 状态判定成熟的单格非耕地作物（如地狱疣、可可豆）
AGE_CROP_MAX_AGE = {
    "minecraft:nether_wart": 3,
    "minecraft:cocoa": 2,
}

# 向上垂直生长的柱状作物及其最大向上收割高度（保留底部 1 格作为根茎）
COLUMN_CROPS_MAX_HEIGHT = {
    "minecraft:reeds": 4,
    "minecraft:cactus": 4,
    "minecraft:bamboo": 16,
    "minecraft:twisting_vines": 25,
}


def isCommonCrop(block_states):
    # type: (dict) -> bool
    return "growth" in block_states


def isAgeCrop(block_name, block_states):
    # type: (str, dict) -> bool
    return block_name in AGE_CROP_MAX_AGE and "age" in block_states


def isAgeCropRiped(block_name, block_states):
    # type: (str, dict) -> bool
    return block_states.get("age") == AGE_CROP_MAX_AGE[block_name]


def isArrisCrop(block_id, block_states):
    # type: (str, dict) -> bool
    return block_id[-7:-1] == "_stage"


def isArrisCropRiped(block_id, block_states):
    # type: (str, dict) -> bool
    return block_id.endswith("_stage7")


def isBlockCrop(block_name):
    # type: (str) -> bool
    return block_name in FULL_BLOCK_CROPS


def isColumnCrop(block_name):
    # type: (str) -> bool
    return block_name in COLUMN_CROPS_MAX_HEIGHT


def getColumnCropMaxHeight(block_name):
    # type: (str) -> int
    return COLUMN_CROPS_MAX_HEIGHT.get(block_name, 0)
