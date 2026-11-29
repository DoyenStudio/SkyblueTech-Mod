# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.internal import GetServer

from skybluetech_scripts.tooldelta.define.item import Item
from skybluetech_scripts.tooldelta.extensions import item_nbt

from ...common.define.id_enum import Machinery
from ...common.events.machinery.battery_matrix import BatteryMatrixCoreStatusUpdate
from .basic import (
    BaseMachine,
)
from .core import RegisterMachine
from .utils.charge import GetCharge, GetIOPower, UpdateCharge, UpdateChargeNBT

K_ITEMS = "st:items"


@RegisterMachine
class BatteryMatrixCore(BaseMachine):
    block_name = Machinery.BATTERY_MATRIX_CORE
    store_rf_max = 1
    slots_num = 27
    is_non_energy_machine = True  # 以防被直接接入电网

    def __init__(self, dim, x, y, z, block_entity_data):
        super(BatteryMatrixCore, self).__init__(dim, x, y, z, block_entity_data)
        self.slots = []  # type: list[BatterySlotAbstract]
        self.update_core_data()
        self._is_cleaning_slot = False
        self.handler.SubscribeOnDestroy(self._battery_matrix_core_on_destroy)
        self.handler.SubscribeOnUnload(self.save_core_data)

    def _battery_matrix_core_on_destroy(self):
        self.save_core_data()
        blocknbt = CF.CreateBlockInfo(LEVEL_ID).GetBlockEntityData(
            self.dim,
            (self.x, self.y, self.z),
        )
        if blocknbt is None:
            return
        exData = blocknbt["exData"]
        items = exData.get(K_ITEMS, [])  # type: list[dict]
        for item_inbt in items:
            GetServer().CreateEngineItemEntity(
                item_nbt.INBT2Item(item_inbt).marshal(),
                self.dim,
                (self.x, self.y, self.z),
            )

    def add_battery(self, battery):
        # type: (Item) -> bool
        if not self.save_core_data():
            return False
        blocknbt = CF.CreateBlockInfo(LEVEL_ID).GetBlockEntityData(
            self.dim,
            (self.x, self.y, self.z),
        )
        if blocknbt is None:
            return False
        exData = blocknbt["exData"]
        items = exData.get(K_ITEMS, [])  # type: list[dict]
        if len(items) >= self.slots_num:
            return False
        items.append(item_nbt.Item2INBT(battery))
        exData[K_ITEMS] = items
        if not CF.CreateBlockInfo(LEVEL_ID).SetBlockEntityData(self.dim, self.xyz, blocknbt):
            return False
        self.update_core_data(blocknbt)
        return True

    def pop_battery(self, index):
        # type: (int) -> Item | None
        if not self.save_core_data():
            return None
        blocknbt = CF.CreateBlockInfo(LEVEL_ID).GetBlockEntityData(
            self.dim,
            (self.x, self.y, self.z),
        )
        if blocknbt is None:
            return None
        exData = blocknbt["exData"]
        items = exData.get(K_ITEMS, [])  # type: list[dict]
        if not 0 <= index < len(self.slots):
            return None
        index = self.slots[index].nbt_index
        if index >= len(items):
            return None
        item = item_nbt.INBT2Item(items.pop(index))
        if item.userData is not None:
            UpdateCharge(
                item, GetCharge(item.userData)[0]
            )  # 刷新取出电池的能量叠加贴图
        exData[K_ITEMS] = items
        if not CF.CreateBlockInfo(LEVEL_ID).SetBlockEntityData(self.dim, self.xyz, blocknbt):
            return None
        self.update_core_data(blocknbt)
        return item

    def gen_update_event(self, first=False):
        return BatteryMatrixCoreStatusUpdate(
            [(v.item_id, v.store_rf, v.store_rf_max) for v in self.slots],
            first,
        )

    def core_tick(self):
        self.save_core_data()

    def calculate_core_store_rf(self):
        return sum(i.store_rf for i in self.slots)

    def calculate_core_store_rf_max(self):
        return sum(i.store_rf_max for i in self.slots)

    def update_core_data(self, block_nbt=None):
        if block_nbt is None:
            block_nbt = CF.CreateBlockInfo(LEVEL_ID).GetBlockEntityData(self.dim, self.xyz)
            if block_nbt is None:
                return
        self.slots = []
        exData = block_nbt["exData"]
        for index, item_inbt in enumerate(exData.get(K_ITEMS, [])):
            item = item_nbt.INBT2Item(item_inbt)
            userdata = item.userData
            if userdata is None:
                continue
            battery = BatterySlotAbstract.load_from_item_userdata(item.id, userdata)
            battery.nbt_index = index
            self.slots.append(battery)

        from .. import transferlib
        transferlib.prepare_batteries(self)

    def save_core_data(self):
        # 仅缓存本次提交的槽号和 RF；其他方块实体字段以最新 NBT 为准。
        changes = {s.nbt_index: (s, s.store_rf) for s in self.slots if s.is_changed()}
        if not changes:
            return True
        blocks = CF.CreateBlockInfo(LEVEL_ID)
        block_nbt = blocks.GetBlockEntityData(self.dim, self.xyz)
        if block_nbt is None:
            return False
        items = block_nbt["exData"].get(K_ITEMS, [])
        for index, (battery, charge) in changes.items():
            if index >= len(items):
                return False
            userdata = items[index].get(item_nbt.INBTKey.USER_DATA)
            if userdata is None:
                return False
            UpdateChargeNBT(battery.item_id, userdata, charge)
        if not blocks.SetBlockEntityData(self.dim, self.xyz, block_nbt):
            return False
        for battery, charge in changes.values():
            battery._orig_store_rf = charge
        return True

    def add_energy(self, rf, from_overflow=False):
        # type: (int, bool) -> int
        for bs in self.slots:
            rf = bs.add_rf(rf)
        return rf

    def output_energy(self, max_rf):
        # type: (int | None) -> int
        if max_rf is None:
            return sum(bs.output_rf() for bs in self.slots)
        else:
            output_rf = 0
            for bs in self.slots:
                rf = bs.output_rf(max_rf - output_rf)
                output_rf += rf
                if output_rf >= max_rf:
                    break
            return output_rf


class BatterySlotAbstract(object):
    def __init__(self, item_id, store_rf, store_rf_max, input_power, output_power):
        # type: (str, int, int, int, int) -> None
        self._orig_store_rf = self.store_rf = store_rf
        self.item_id = item_id
        self.store_rf_max = store_rf_max
        self.input_power = input_power * 5
        self.output_power = (
            output_power * 5
        )  # TODO: 规范化代码, 因为机器的输出 tick 是 5t 所以单次最大输出要乘以 5

    @classmethod
    def load_from_item_userdata(
        cls,
        item_id,  # type: str
        ud,  # type: dict
    ):
        charge, charge_max = GetCharge(ud)
        input_power, output_power = GetIOPower(ud)
        return cls(item_id, charge, charge_max, input_power, output_power)

    def save_to_item(self, item, owner=None):
        # type: (Item, str | None) -> None
        ud = item.userData
        if not ud:
            return
        UpdateCharge(item, self.store_rf)
        self._orig_store_rf = self.store_rf

    def save_to_item_userdata(self, ud, owner=None):
        # type: (dict, str | None) -> None
        UpdateChargeNBT(self.item_id, ud, self.store_rf)
        self._orig_store_rf = self.store_rf

    def add_rf(self, rf):
        # type: (int) -> int
        power_in = min(self.input_power, rf)
        power_in_overflow = rf - power_in
        charge_in = min(power_in, self.store_rf_max - self.store_rf)
        charge_in_overflow = power_in - charge_in
        self.store_rf += charge_in
        return power_in_overflow + charge_in_overflow

    def output_rf(self, max_rf=None):
        # type: (int | None) -> int
        if max_rf is None:
            rf = min(self.store_rf, self.output_power)
        else:
            rf = min(self.store_rf, self.output_power, max_rf)
        self.store_rf -= rf
        return rf

    def is_changed(self):
        return self.store_rf != self._orig_store_rf
