# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.internal import GetServer

from skybluetech_scripts.tooldelta.define.item import Item

from ...common.define.id_enum import Machinery, Upgraders
from ...common.machinery_def.farming_station import (
    COMMON_CROP_MAX_GROWTH,
    FRUITLESS_CROPS,
    STORE_RF_MAX,
    getColumnCropMaxHeight,
    isAgeCrop,
    isAgeCropRiped,
    isArrisCrop,
    isArrisCropRiped,
    isBlockCrop,
    isColumnCrop,
    isCommonCrop,
)
from .basic import GUIControl, UpgradeControl, BaseSpeedControl
from .core import RegisterMachine

DXZ = 2
DXZ_EXPANDED = 8
DZ_EXPANDED = 8
Y_OFFSET = 2


@RegisterMachine
class FarmingStation(UpgradeControl, GUIControl):
    block_name = Machinery.FARMING_STATION
    use_global_tick = True
    dump_progress_to_block_entity_data = True
    store_rf_max = STORE_RF_MAX
    running_power = 30
    origin_process_ticks = 20 * 5
    item_input_slots = ()
    item_output_slots = tuple(range(24))
    upgrade_slot_start = 24
    upgrade_slots = 4
    allow_upgraders = frozenset({
        Upgraders.BASIC_ENERGY_UPGRADER,
        Upgraders.GENERIC_EXPANSION_UPGRADER,
        Upgraders.GENERIC_AUTO_EJECTION,
    })

    def __init__(self, dim, x, y, z, block_entity_data):
        super(FarmingStation, self).__init__(dim, x, y, z, block_entity_data)
        self.handler.SubscribeOnTicking(self._farming_station_on_ticking)

    def _farming_station_on_ticking(self):
        # 1t 内如果处理多次任务会导致卡顿
        # 直接忽略 1t 内任务的多次处理
        if BaseSpeedControl.ProcessOnce(self):
            self.run_once()

    def run_once(self):
        ok, max_harvest_y = self.collect_crops()
        if not ok:
            return False
        dxz = self._get_dxz()
        entity_ids = (
            CF.CreateGame(LEVEL_ID).GetEntitiesInSquareArea(
                None,
                (self.x - dxz, self.y + Y_OFFSET, self.z - dxz),
                (self.x + dxz + 1, max_harvest_y + 1, self.z + dxz + 1),
                self.dim,
            )
            or []
        )
        items = []
        for entity_id in entity_ids:
            raw_item = CF.CreateItem(LEVEL_ID).GetDroppedItem(entity_id, True)
            if raw_item is None:
                continue
            items.append(Item.from_dict(raw_item))
            GetServer().DestroyEntity(entity_id)
        for item in items:
            item_rest = self.OutputItem(item)
            if item_rest is not None:
                GetServer().CreateEngineItemEntity(
                    item_rest.marshal(),
                    self.dim,
                    (self.x, self.y - 1, self.z),
                )
        return True

    def collect_crops(self):
        # type: () -> tuple[bool, int]
        dim = self.dim
        _x = self.x
        _y = self.y + Y_OFFSET
        _z = self.z
        collected = False
        max_harvest_y = _y + 1
        dxz = self._get_dxz()
        for x in range(_x - dxz, _x + dxz + 1):
            for z in range(_z - dxz, _z + dxz + 1):
                bname = (
                    CF.CreateBlockInfo(LEVEL_ID).GetBlockNew(
                        (x, _y, z),
                        dim,
                    )
                    or {}
                ).get("name")
                if bname is None:
                    continue
                if isBlockCrop(bname):
                    _breakBlock(dim, (x, _y, z))
                    collected = True
                    self.ReducePower()
                    if not self.PowerEnough():
                        return collected, max_harvest_y
                    continue
                if isColumnCrop(bname):
                    top_y = self._collect_column_crop(dim, x, _y, z, bname)
                    if top_y > _y:
                        collected = True
                        if top_y > max_harvest_y:
                            max_harvest_y = top_y
                        if not self.PowerEnough():
                            return collected, max_harvest_y
                    continue
                bstates = CF.CreateBlockState(LEVEL_ID).GetBlockStates((x, _y, z), dim)
                if bstates is None:
                    continue
                if isRipedCrop(bname, bstates):
                    _breakAndResetBlock(dim, (x, _y, z), bname, bstates)
                    collected = True
                    self.ReducePower()
                    if not self.PowerEnough():
                        return collected, max_harvest_y
        return collected, max_harvest_y

    def _collect_column_crop(self, dim, x, base_y, z, bname):
        # type: (int, int, int, int, str) -> int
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
            if not self.PowerEnough():
                break
            _breakBlock(dim, (x, cy, z))
            if cy > harvested_top_y:
                harvested_top_y = cy
            self.ReducePower()
        return harvested_top_y

    def can_output(self, expected_output_item_id, output_slot_item):
        # type: (str, Item | None) -> bool
        return output_slot_item is None or (
            output_slot_item.newItemName == expected_output_item_id
            and not output_slot_item.StackFull()
        )

    def _get_dxz(self):
        # type: () -> int
        if self.HasUpgrader(Upgraders.GENERIC_EXPANSION_UPGRADER):
            return DXZ_EXPANDED
        return DXZ


def isRipedCrop(block_name, block_states):
    # type: (str, dict) -> bool
    if block_name in FRUITLESS_CROPS:
        return False
    if isCommonCrop(block_states):
        max_growth = COMMON_CROP_MAX_GROWTH.get(block_name, 7)
        return block_states.get("growth") == max_growth
    elif isAgeCrop(block_name, block_states):
        return isAgeCropRiped(block_name, block_states)
    elif isArrisCrop(block_name, block_states):
        return isArrisCropRiped(block_name, block_states)
    else:
        return False


def getResetCropAux(block_name, block_states):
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
    aux = (
        getResetCropAux(block_name, block_states)
        if block_states is not None
        else 0
    )
    CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
        xyz,
        {"name": block_name, "aux": aux},
        1,
        dimensionId=dim,
        isLegacy=bool(aux),
    )
