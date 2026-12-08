# coding=utf-8
from skybluetech_scripts.tooldelta.define.item import Item
from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.skybluetech.common.define.id_enum import Machinery, Upgraders
from skybluetech_scripts.skybluetech.common.machinery_def.farming_station import (
    STORE_RF_MAX,
)

from ..basic import BaseSpeedControl, GUIControl, UpgradeControl
from ..core import RegisterMachine
from .harvest import collectCrops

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
        dxz = self._get_dxz()
        ok, max_harvest_y = collectCrops(
            self.dim,
            self.x,
            self.y + Y_OFFSET,
            self.z,
            dxz,
            self.PowerEnough,
            self.ReducePower,
        )
        if not ok:
            return False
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
