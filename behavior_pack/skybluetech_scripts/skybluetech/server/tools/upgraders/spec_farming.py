# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.events.server import ServerItemUseOnEvent

from skybluetech_scripts.skybluetech.common.define.id_enum import ObjectUpgraders
from ...machinery.farming_station import getResetCropTarget, isRipedCrop
from ...machinery.utils.charge import GetCharge, UpdateCharge
from .register import RegisterItemUseOnCallback
from .utils import GetUpgraderLevel

POWER_COST = 2000

DIRTLIKE_BLOCK = {"minecraft:dirt", "minecraft:grass_block"}
HOE_POWER_COST = 200


def getCropsRiped(dim, _x, _y, _z, radius):
    # type: (int, int, int, int, int) -> list[tuple[int, int, int, int, str, int, bool]]
    res = []  # type: list[tuple[int, int, int, int, str, int, bool]]
    for x in range(_x - radius, _x + radius + 1):
        for z in range(_z - radius, _z + radius + 1):
            block_id = (CF.CreateBlockInfo(LEVEL_ID).GetBlockNew((x, _y, z), dim) or {}).get("name")
            if block_id is None:
                continue
            block_states = CF.CreateBlockState(LEVEL_ID).GetBlockStates((x, _y, z), dim) or {}
            if isRipedCrop(block_id, block_states):
                reset_name, reset_aux, update_neighbors = getResetCropTarget(block_id, block_states)
                res.append((dim, x, _y, z, reset_name, reset_aux, update_neighbors))
    return res


def onHarvest(event, item_ud, upgrader_ud):
    # type: (ServerItemUseOnEvent, dict, dict) -> None
    item = event.item
    r = GetUpgraderLevel(upgrader_ud)
    if event.blockName in DIRTLIKE_BLOCK:
        charge, _ = GetCharge(item_ud)
        if charge < HOE_POWER_COST:
            event.cancel()
            return
    else:
        crops_riped = getCropsRiped(event.dimensionId, event.x, event.y, event.z, r)
        if not crops_riped:
            return
        charge, _ = GetCharge(item_ud)
        if charge < POWER_COST:
            return
        charge -= POWER_COST
        for dim, x, y, z, reset_name, reset_aux, update_neighbors in crops_riped:
            CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
                (x, y, z),
                {"name": reset_name, "aux": reset_aux},
                1,
                dimensionId=dim,
                isLegacy=bool(reset_aux),
                updateNeighbors=update_neighbors,
            )
        UpdateCharge(item, charge)
        CF.CreateItem(event.entityId).SpawnItemToPlayerCarried(item.marshal(), event.entityId)


RegisterItemUseOnCallback(ObjectUpgraders.SPEC_FARMING, onHarvest)
