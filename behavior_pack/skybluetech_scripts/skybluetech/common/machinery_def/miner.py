# coding=utf-8
from ..define.id_enum import fluids
from .mini_miner import K_DIGGING_POS, K_WORK_MODE, WorkMode

USE_FLUID = fluids.CommonOil.LUBRICANT
VOLUME_COST_ONCE = 8
STORE_RF_MAX = 20000
RUNNING_POWER = 320
MAX_FLUID_VOLUME = 4000

MINING_RADIUS_NORMAL = 16
MINING_RADIUS_EXPANDED = 24
MINING_DEPTH_Y = 64


class MinerLayer:
    BASE = 0
    CONTROLLER = 1
    SIDE_NORTH = 2
    SIDE_SOUTH = 3
    SIDE_WEST = 4
    SIDE_EAST = 5


# 相对基座 (layer=0) 的各层坐标偏移
LAYER_BASE_OFFSETS = {
    MinerLayer.BASE: (0, 0, 0),
    MinerLayer.CONTROLLER: (0, 1, 0),
    MinerLayer.SIDE_NORTH: (0, 0, -1),
    MinerLayer.SIDE_SOUTH: (0, 0, 1),
    MinerLayer.SIDE_WEST: (-1, 0, 0),
    MinerLayer.SIDE_EAST: (1, 0, 0),
}

# 各层指向基座的坐标偏移
LAYER_TO_BASE_OFFSET = {
    layer: (-dx, -dy, -dz)
    for layer, (dx, dy, dz) in LAYER_BASE_OFFSETS.items()
}

# 各层指向控制器 (layer=1) 的坐标偏移
LAYER_TO_CONTROLLER_OFFSET = {
    layer: (-dx, 1 - dy, -dz)
    for layer, (dx, dy, dz) in LAYER_BASE_OFFSETS.items()
}

__all__ = (
    "K_DIGGING_POS",
    "K_WORK_MODE",
    "WorkMode",
    "USE_FLUID",
    "VOLUME_COST_ONCE",
    "STORE_RF_MAX",
    "RUNNING_POWER",
    "MAX_FLUID_VOLUME",
    "MINING_RADIUS_NORMAL",
    "MINING_RADIUS_EXPANDED",
    "MINING_DEPTH_Y",
    "MinerLayer",
    "LAYER_BASE_OFFSETS",
    "LAYER_TO_BASE_OFFSET",
    "LAYER_TO_CONTROLLER_OFFSET",
)
