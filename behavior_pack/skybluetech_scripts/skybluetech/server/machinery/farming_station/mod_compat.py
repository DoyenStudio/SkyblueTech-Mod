# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

# TYPE_CHECKING
if 0 > 1:
    import typing
# TYPE_CHECKING END

# 按方块命名空间注册的模组联动回调表：
# - harvest_handler(dim, x, y, z, block_name, power_enough, reduce_power) -> (handled, collected, max_harvest_y)
# - riped_resolver(block_name, block_states) -> (reset_block_name, reset_aux, update_neighbors) | None
_MOD_HARVEST_HANDLERS = {}  # type: dict[str, typing.Callable]
_MOD_RIPED_RESOLVERS = {}  # type: dict[str, typing.Callable]


def registerModCropHarvestHandler(namespace, handler):
    # type: (str, typing.Callable) -> None
    _MOD_HARVEST_HANDLERS[namespace] = handler


def registerModCropRipedResolver(namespace, resolver):
    # type: (str, typing.Callable) -> None
    _MOD_RIPED_RESOLVERS[namespace] = resolver


def _getNamespace(block_name):
    # type: (str) -> str
    sep = block_name.find(":")
    return block_name[:sep] if sep > 0 else ""


def tryHarvestModCrop(dim, x, y, z, block_name, power_enough, reduce_power):
    # type: (int, int, int, int, str, typing.Callable[[], bool], typing.Callable[[], None]) -> tuple[bool, bool, int]
    handler = _MOD_HARVEST_HANDLERS.get(_getNamespace(block_name))
    if handler is None:
        return False, False, y
    return handler(dim, x, y, z, block_name, power_enough, reduce_power)


def resolveModRipedCrop(block_name, block_states):
    # type: (str, dict) -> tuple[str, int, bool] | None
    resolver = _MOD_RIPED_RESOLVERS.get(_getNamespace(block_name))
    if resolver is None:
        return None
    return resolver(block_name, block_states)


# ==============================================================================
# 棱花农夫乐事 (arrisFarmersDelight) 联动适配
# ==============================================================================

ARRIS_GROWTH_MAX = 7

# 分方块 ID 作物：成熟方块 ID -> 补种/重置目标方块 ID
# 不能按 "_stage" 泛匹配，否则会误判盘装食物（如 rice_roll_medley_block_stage7）或有机堆肥
ARRIS_RIPED_CROP_RESET_MAP = {
    "arris:cabbages_stage7": "arris:cabbages_stage0",
    "arris:budding_tomatoes_stage6": "arris:budding_tomatoes_stage0",
    "arris:tomatoes_vine_stage3": "arris:tomatoes_vine_stage0",
    "arris:onions_stage3": "arris:onions_stage0",
    "arris:rich_soil_wheat7": "arris:rich_soil_wheat0",
    "arris:rich_soil_beetroot3": "arris:rich_soil_beetroot0",
    "arris:rich_soil_carrots3": "arris:rich_soil_carrots0",
    "arris:rich_soil_potatoes3": "arris:rich_soil_potatoes0",
    "arris:rich_soil_torchflower2": "arris:rich_soil_torchflower0",
    "arris:rice_upper_crop_stage3": "minecraft:air",
}

# 重置时需关闭邻居更新的 Arris 作物，避免触发上方攀爬番茄藤的邻块脱落检测
ARRIS_NO_NEIGHBOR_UPDATE_CROPS = {
    "arris:budding_tomatoes_stage6",
    "arris:tomatoes_vine_stage3",
}

ARRIS_RICE_SUPPORTING = "arris:rice_supporting"
ARRIS_RICE_UPPER_RIPED = "arris:rice_upper_crop_stage3"

ARRIS_TOMATO_BASE_PREFIX = "arris:budding_tomatoes_stage"
ARRIS_TOMATO_VINE_STAGES = {
    "arris:tomatoes_vine_stage0",
    "arris:tomatoes_vine_stage1",
    "arris:tomatoes_vine_stage2",
    "arris:tomatoes_vine_stage3",
}
ARRIS_TOMATO_VINE_RIPED = "arris:tomatoes_vine_stage3"
ARRIS_TOMATO_VINE_MAX_HEIGHT = 16


def _setBlockDestroy(dim, xyz, reset_name, update_neighbors=True):
    # type: (int, tuple[int, int, int], str, bool) -> None
    CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
        xyz,
        {"name": reset_name, "aux": 0},
        1,
        dimensionId=dim,
        updateNeighbors=update_neighbors,
    )


def _resolveArrisRipedCrop(block_name, block_states):
    # type: (str, dict) -> tuple[str, int, bool] | None
    reset_name = ARRIS_RIPED_CROP_RESET_MAP.get(block_name)
    if reset_name is not None:
        return (reset_name, 0, block_name not in ARRIS_NO_NEIGHBOR_UPDATE_CROPS)
    if "arris:growth" in block_states and block_states.get("arris:growth") == ARRIS_GROWTH_MAX:
        return (block_name, 0, True)
    return None


def _harvestArrisTomatoVines(dim, x, base_y, z, power_enough, reduce_power):
    # type: (int, int, int, int, typing.Callable[[], bool], typing.Callable[[], None]) -> int
    harvested_top_y = base_y
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    for dy in range(1, ARRIS_TOMATO_VINE_MAX_HEIGHT + 1):
        cy = base_y + dy
        above = block_info.GetBlockNew((x, cy, z), dim)
        above_name = above.get("name") if above is not None else None
        if above_name not in ARRIS_TOMATO_VINE_STAGES:
            break
        if above_name == ARRIS_TOMATO_VINE_RIPED:
            if not power_enough():
                break
            _setBlockDestroy(
                dim,
                (x, cy, z),
                ARRIS_RIPED_CROP_RESET_MAP[above_name],
                update_neighbors=False,
            )
            harvested_top_y = cy
            reduce_power()
    return harvested_top_y


def _harvestArrisCrop(dim, x, y, z, block_name, power_enough, reduce_power):
    # type: (int, int, int, int, str, typing.Callable[[], bool], typing.Callable[[], None]) -> tuple[bool, bool, int]
    if block_name == ARRIS_RICE_SUPPORTING:
        above = CF.CreateBlockInfo(LEVEL_ID).GetBlockNew((x, y + 1, z), dim)
        if above is not None and above.get("name") == ARRIS_RICE_UPPER_RIPED:
            _setBlockDestroy(dim, (x, y + 1, z), "minecraft:air", update_neighbors=True)
            reduce_power()
            return True, True, y + 1
        return True, False, y

    if block_name.startswith(ARRIS_TOMATO_BASE_PREFIX):
        collected = False
        max_y = y
        reset_name = ARRIS_RIPED_CROP_RESET_MAP.get(block_name)
        if reset_name is not None:
            _setBlockDestroy(dim, (x, y, z), reset_name, update_neighbors=False)
            collected = True
            reduce_power()
            if not power_enough():
                return True, collected, max_y
        top_y = _harvestArrisTomatoVines(dim, x, y, z, power_enough, reduce_power)
        if top_y > y:
            collected = True
            max_y = top_y
        return True, collected, max_y

    reset_name = ARRIS_RIPED_CROP_RESET_MAP.get(block_name)
    if reset_name is not None:
        _setBlockDestroy(
            dim,
            (x, y, z),
            reset_name,
            update_neighbors=block_name not in ARRIS_NO_NEIGHBOR_UPDATE_CROPS,
        )
        reduce_power()
        return True, True, y

    bstates = CF.CreateBlockState(LEVEL_ID).GetBlockStates((x, y, z), dim)
    if bstates is not None and "arris:growth" in bstates:
        if bstates.get("arris:growth") == ARRIS_GROWTH_MAX:
            _setBlockDestroy(dim, (x, y, z), block_name, update_neighbors=True)
            reduce_power()
            return True, True, y
        return True, False, y

    return False, False, y


registerModCropHarvestHandler("arris", _harvestArrisCrop)
registerModCropRipedResolver("arris", _resolveArrisRipedCrop)
