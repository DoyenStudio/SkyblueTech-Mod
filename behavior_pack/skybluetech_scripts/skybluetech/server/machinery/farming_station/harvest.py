# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.skybluetech.common.machinery_def.farming_station import (
    COMMON_CROP_MAX_GROWTH,
    FRUITLESS_CROPS,
    getColumnCropMaxHeight,
    isAgeCrop,
    isAgeCropRiped,
    isBlockCrop,
    isColumnCrop,
    isCommonCrop,
)

from .mod_compat import resolveModRipedCrop, tryHarvestModCrop

# TYPE_CHECKING
if 0 > 1:
    import typing
# TYPE_CHECKING END


def collectCrops(dim, center_x, base_y, center_z, dxz, power_enough, reduce_power):
    # type: (int, int, int, int, int, typing.Callable[[], bool], typing.Callable[[], None]) -> tuple[bool, int]
    collected = False
    max_harvest_y = base_y + 1
    for x in range(center_x - dxz, center_x + dxz + 1):
        for z in range(center_z - dxz, center_z + dxz + 1):
            bname = (
                CF.CreateBlockInfo(LEVEL_ID).GetBlockNew(
                    (x, base_y, z),
                    dim,
                )
                or {}
            ).get("name")
            if bname is None:
                continue
            if isBlockCrop(bname):
                _breakBlock(dim, (x, base_y, z))
                collected = True
                reduce_power()
                if not power_enough():
                    return collected, max_harvest_y
                continue
            if isColumnCrop(bname):
                top_y = _collectColumnCrop(
                    dim, x, base_y, z, bname, power_enough, reduce_power
                )
                if top_y > base_y:
                    collected = True
                    if top_y > max_harvest_y:
                        max_harvest_y = top_y
                    if not power_enough():
                        return collected, max_harvest_y
                continue
            handled, mod_collected, mod_top_y = tryHarvestModCrop(
                dim, x, base_y, z, bname, power_enough, reduce_power
            )
            if handled:
                if mod_collected:
                    collected = True
                    if mod_top_y > max_harvest_y:
                        max_harvest_y = mod_top_y
                    if not power_enough():
                        return collected, max_harvest_y
                continue
            bstates = CF.CreateBlockState(LEVEL_ID).GetBlockStates((x, base_y, z), dim)
            if bstates is None:
                continue
            if isRipedCrop(bname, bstates):
                _breakAndResetBlock(dim, (x, base_y, z), bname, bstates)
                collected = True
                reduce_power()
                if not power_enough():
                    return collected, max_harvest_y
    return collected, max_harvest_y


def _collectColumnCrop(dim, x, base_y, z, bname, power_enough, reduce_power):
    # type: (int, int, int, int, str, typing.Callable[[], bool], typing.Callable[[], None]) -> int
    max_height = getColumnCropMaxHeight(bname)
    top_y = base_y
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    for dy in range(1, max_height + 1):
        cy = base_y + dy
        above = block_info.GetBlockNew((x, cy, z), dim)
        if above is None or above.get("name") != bname:
            break
        top_y = cy
    if top_y == base_y:
        return base_y
    harvested_top_y = base_y
    for cy in range(top_y, base_y, -1):
        if not power_enough():
            break
        _breakBlock(dim, (x, cy, z))
        if cy > harvested_top_y:
            harvested_top_y = cy
        reduce_power()
    return harvested_top_y


def isRipedCrop(block_name, block_states):
    # type: (str, dict) -> bool
    if block_name in FRUITLESS_CROPS:
        return False
    if isCommonCrop(block_states):
        max_growth = COMMON_CROP_MAX_GROWTH.get(block_name, 7)
        return block_states.get("growth") == max_growth
    elif isAgeCrop(block_name, block_states):
        return isAgeCropRiped(block_name, block_states)
    else:
        return resolveModRipedCrop(block_name, block_states) is not None


def _getResetCropAux(block_name, block_states):
    # type: (str, dict) -> int
    # 可可豆补种时需保留附着朝向 direction，仅将 age 归零
    if block_name == "minecraft:cocoa" and "direction" in block_states:
        reset_states = dict(block_states)
        reset_states["age"] = 0
        aux = CF.CreateBlockState(LEVEL_ID).GetBlockAuxValueFromStates(
            block_name,
            reset_states,
        )
        if aux is not None and aux >= 0:
            return aux
    return 0


def getResetCropTarget(block_name, block_states=None):
    # type: (str, dict | None) -> tuple[str, int, bool]
    mod_target = resolveModRipedCrop(block_name, block_states or {})
    if mod_target is not None:
        return mod_target
    aux = (
        _getResetCropAux(block_name, block_states)
        if block_states is not None
        else 0
    )
    return (block_name, aux, True)


def _breakBlock(dim, xyz):
    # type: (int, tuple[int, int, int]) -> None
    CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
        xyz,
        {"name": "minecraft:air", "aux": 0},
        1,
        dimensionId=dim,
    )


def _breakAndResetBlock(dim, xyz, block_name, block_states=None):
    # type: (int, tuple[int, int, int], str, dict | None) -> None
    reset_name, aux, update_neighbors = getResetCropTarget(block_name, block_states)
    CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
        xyz,
        {"name": reset_name, "aux": aux},
        1,
        dimensionId=dim,
        isLegacy=bool(aux),
        updateNeighbors=update_neighbors,
    )
