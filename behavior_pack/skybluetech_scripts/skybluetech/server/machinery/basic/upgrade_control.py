# coding=utf-8
from math import ceil

from ..core import slow_ticking
from ..utils.upgrader_handlers import (
    AutoEjectionController,
    FluidAutoEjectionController,
)
from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.skybluetech.common.define import flags
from skybluetech_scripts.skybluetech.common.define.id_enum.items import Upgraders
from skybluetech_scripts.skybluetech.common.machinery_def.upgraders import (
    POWER_NEGATIVE,
    POWER_POSITIVE,
    SPEED_NEGATIVE,
    SPEED_POSITIVE,
)
from skybluetech_scripts.skybluetech.common.misc.auto_ejection_upgrader import (
    ReadAutoEjectionMask,
)

from skybluetech_scripts.tooldelta.define.item import Item
from skybluetech_scripts.tooldelta.events.server.item import (
    PlayerTryPutCustomContainerItemServerEvent,
)

from .item_container import ItemContainer
from .base_machine import BaseMachine
from .multi_fluid_container import MultiFluidContainer
from .sp_control import SPControl


class ItemUpgradeControl(ItemContainer):
    """
    代表可接受升级卡的机器基类。

    类属性:
        upgrade_slot_start (int): 升级槽起始槽位
        upgrade_slots (int): 升级槽数量
        allow_upgraders (frozenset[str]): 可接受的机器升级卡ID。

    """

    upgrade_slot_start = 2  # type: int
    upgrade_slots = 1  # type: int
    allow_upgraders = frozenset({
        Upgraders.GENERIC_AUTO_EJECTION,
        Upgraders.GENERIC_AUTO_EJECTION_FLUID,
    })  # type: set[str] | frozenset[str]
    auto_eject_allowed_faces = None  # type: tuple[int, ...] | None
    fluid_auto_eject_allowed_faces = None  # type: tuple[int, ...] | None

    def __init__(self, dim, x, y, z, block_entity_data):
        super(ItemUpgradeControl, self).__init__(dim, x, y, z, block_entity_data)
        self._auto_eject = AutoEjectionController(self)
        self._fluid_auto_eject = (
            FluidAutoEjectionController(self)
            if isinstance(self, MultiFluidContainer) and self.fluid_output_slots
            else None
        )
        self._pending_auto_eject_mask = None  # type: int | None
        self._pending_fluid_auto_eject_mask = None  # type: int | None
        self._load_upgraders()
        self.handler.SubscribeOnCustomCotainerPutItem(self._upgrade_control_on_custom_cotainer_put_item)
        self.handler.SubscribeOnSlotUpdate(self._upgrade_control_on_slot_update)
        self.handler.SubscribeOnUnload(self._upgrade_control_on_unload)
        if self._fluid_auto_eject is not None:
            self.handler.SubscribeOnAddedFluid(self._upgrade_control_on_added_fluid)
            self.handler.SubscribeOnReducedFluid(self._upgrade_control_on_reduced_fluid)

    def _load_upgraders(self):
        self._refresh_upgraders()
        self._auto_eject.on_loaded()
        if self._fluid_auto_eject is not None:
            self._fluid_auto_eject.on_loaded()

    def _upgrade_control_on_unload(self):
        self._auto_eject.cancel_retry()
        if self._fluid_auto_eject is not None:
            self._fluid_auto_eject.cancel_retry()

    def _upgrade_control_on_added_fluid(self, slot, fluid_id, fluid_volume, is_final):
        self._fluid_auto_eject.on_added_fluid(slot, is_final)

    def _upgrade_control_on_reduced_fluid(self, slot, fluid_id, reduced_fluid_volume, is_final):
        self._fluid_auto_eject.on_reduced_fluid(slot, is_final)

    def InUpgradeSlot(self, slot):
        # type: (int) -> bool
        return (
            slot >= self.upgrade_slot_start
            and slot < self.upgrade_slot_start + self.upgrade_slots
        )

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        if not self.InUpgradeSlot(slot):
            return ItemContainer.IsValidInput(self, slot, item)
        results = (
            ItemContainer.IsValidInput(self, slot, item),
            self._item_is_valid_upgrader(item),
            not self._other_slot_has_same_upgrader(slot, item.id),
        )
        return all(results)

    def _upgrade_control_on_custom_cotainer_put_item(self, event):
        # type: (PlayerTryPutCustomContainerItemServerEvent) -> None
        "超类方法, 处理玩家向升级槽放入物品的事件。"
        if not self.InUpgradeSlot(event.collectionIndex):
            return
        if not self._item_is_valid_upgrader(event.item):
            event.cancel()
            return
        # 升级槽已有物品则禁止放入
        existing = self.GetSlotItem(event.collectionIndex)
        if existing is not None:
            event.cancel()
            return
        # 不能在不同槽位放入相同的升级
        if self._other_slot_has_same_upgrader(event.collectionIndex, event.item.id):
            event.cancel()
            return

    def _upgrade_control_on_slot_update(self, slot):
        # type: (int) -> None
        "超类方法更新升级槽数据。"
        if not self.InUpgradeSlot(slot):
            self._auto_eject.on_output_slot_update(slot)
            return
        # 如果一次性放入多个升级，多余升级变成掉落物，只保留一个
        item = self.GetSlotItem(slot)
        if item is not None and item.count > 1:
            extra_item = item.copy()
            extra_item.count = item.count - 1
            px, py, pz = self.xyz
            GetServer().CreateEngineItemEntity(
                extra_item.marshal(),
                self.dim,
                (px + 0.5, py + 0.5, pz + 0.5),
            )
            item.count = 1
            self.SetSlotItem(slot, item)
        prev_targets = self._auto_eject.targets
        prev_fluid_targets = (
            self._fluid_auto_eject.targets
            if self._fluid_auto_eject is not None
            else ()
        )
        self._refresh_upgraders()
        if self._auto_eject.targets and self._auto_eject.targets != prev_targets:
            self.FlushOutputSlots(self.item_output_slots)
        if (
            self._fluid_auto_eject is not None
            and self._fluid_auto_eject.has_targets()
            and self._fluid_auto_eject.targets != prev_fluid_targets
        ):
            self.FlushFluidOutputSlots(self.fluid_output_slots, force=True)

    def _refresh_upgraders(self):
        # type: () -> None
        upgraders, auto_eject_mask, fluid_auto_eject_mask = self._scan_upgraders()
        self._pending_auto_eject_mask = auto_eject_mask
        self._pending_fluid_auto_eject_mask = fluid_auto_eject_mask
        try:
            self.UpdateUpgraders(upgraders)
        finally:
            self._pending_auto_eject_mask = None
            self._pending_fluid_auto_eject_mask = None

    def _scan_upgraders(self):
        # type: () -> tuple[dict[str, int], int, int]
        res = {}  # type: dict[str, int]
        auto_eject_mask = 0
        fluid_auto_eject_mask = 0
        for i in range(
            self.upgrade_slot_start, self.upgrade_slot_start + self.upgrade_slots
        ):
            item = self.GetSlotItem(i, get_user_data=False)
            if item is None:
                continue
            res[item.id] = item.count
            if item.id == Upgraders.GENERIC_AUTO_EJECTION:
                full_item = self.GetSlotItem(i, get_user_data=True)
                auto_eject_mask = ReadAutoEjectionMask(
                    full_item.userData if full_item is not None else None
                )
            elif item.id == Upgraders.GENERIC_AUTO_EJECTION_FLUID:
                full_item = self.GetSlotItem(i, get_user_data=True)
                fluid_auto_eject_mask = ReadAutoEjectionMask(
                    full_item.userData if full_item is not None else None
                )
        return res, auto_eject_mask, fluid_auto_eject_mask

    def GetAllUpgraders(self):
        # type: () -> dict[str, int]
        """
        获取所有升级卡。

        Returns:
            dict[str, int]: 升级卡字典, 键为升级卡 ID, 值为升级卡数量。
        """
        res = {}  # type: dict[str, int]
        for i in range(
            self.upgrade_slot_start, self.upgrade_slot_start + self.upgrade_slots
        ):
            item = self.GetSlotItem(i, get_user_data=False)
            if item is None:
                continue
            res[item.id] = item.count
        return res

    def FlushOutputSlots(self, slots):
        # type: (list[int] | tuple[int, ...]) -> bool
        if self._auto_eject.targets:
            return self._auto_eject_item(slots)
        return False

    def FlushFluidOutputSlots(self, slots, force=False):
        # type: (list[int] | tuple[int, ...], bool) -> bool
        if self._fluid_auto_eject is not None and self._fluid_auto_eject.has_targets():
            return self._fluid_auto_eject.eject(slots, force=force)
        return False

    def OutputItem(self, item):
        # type: (Item) -> Item | None
        rest = ItemContainer.OutputItem(self, item)
        if self.FlushOutputSlots(self.item_output_slots) and rest is not None:
            rest = ItemContainer.OutputItem(self, rest)
            self.FlushOutputSlots(self.item_output_slots)
        return rest

    def UpdateUpgraders(self, upgraders):
        # type: (dict[str, int]) -> None
        self._upgraders = upgraders
        self._auto_eject.update(
            Upgraders.GENERIC_AUTO_EJECTION in upgraders,
            self._pending_auto_eject_mask,
        )
        if self._fluid_auto_eject is not None:
            self._fluid_auto_eject.update(
                Upgraders.GENERIC_AUTO_EJECTION_FLUID in upgraders,
                self._pending_fluid_auto_eject_mask,
            )

    def HasUpgrader(self, item_id):
        # type: (str) -> bool
        return item_id in self._upgraders

    def _other_slot_has_same_upgrader(self, slot, item_name):
        # type: (int, str) -> bool
        slot_range = range(
            self.upgrade_slot_start, self.upgrade_slot_start + self.upgrade_slots
        )
        for i in slot_range:
            slotitem = self.GetSlotItem(i, get_user_data=False)
            if (
                slotitem is not None
                and i != slot
                and slotitem.id == item_name
            ):
                return True
        return False

    def _item_is_valid_upgrader(self, item):
        # type: (Item) -> bool
        if item.id not in self.allow_upgraders:
            return False
        if item.id == Upgraders.GENERIC_AUTO_EJECTION_FLUID:
            return self._fluid_auto_eject is not None
        return True

    def _auto_eject_item(self, slots):
        # type: (list[int] | tuple[int, ...]) -> bool
        return self._auto_eject.eject(slots)


class UpgradeControl(ItemUpgradeControl, SPControl):
    """提供速度和能耗升级的机器基类。"""

    upgrade_slots = 4
    allow_upgraders = frozenset()

    def _load_upgraders(self):
        self._basic_max_rf_store = self.store_rf_max
        self._power_cost_relative = 1.0
        super(UpgradeControl, self)._load_upgraders()

    def AddPower(self, rf):
        pending = slow_ticking.pending_ticks(self.handler)
        if pending:
            stored = self.store_rf
            cost = round(self.running_power * self._power_cost_relative)
            # 连续供电时保留合并机会。触及电量、容量或下一批边界才先结旧账。
            if (stored < pending * cost or stored + rf > self.store_rf_max
                    or self.ticks_left <= pending * self.reduce_ticks):
                self.handler.FlushSlowTicks()
        return super(UpgradeControl, self).AddPower(rf)

    def ReducePower(self, rf=None, bypass_upgraders=False):
        # type: (int | None, bool) -> None
        if rf is None:
            rf = self.running_power
        if not bypass_upgraders:
            rf = round(rf * self._power_cost_relative)
        BaseMachine.ReducePower(self, rf)

    def PowerEnough(self):
        # type: () -> bool
        res = self.store_rf >= round(self.running_power * self._power_cost_relative)
        if res:
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_POWER_LACK)
        else:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_POWER_LACK)
        return res

    def PayWorkTicks(self, limit):
        """按逐刻取整后的实际功率购买最多 limit 个运行刻。"""
        if not self.PowerEnough():
            return 0
        cost = round(self.running_power * self._power_cost_relative)
        paid = min(limit, int(self.store_rf // cost)) if cost > 0 else limit
        self.ReducePower(paid * cost, bypass_upgraders=True)
        return paid

    def UpdateUpgraders(self, upgraders):
        # type: (dict[str, int]) -> None
        super(UpgradeControl, self).UpdateUpgraders(upgraders)
        speed_pos = 1.0
        speed_neg = 1.0
        power_pos = 1.0
        power_neg = 1.0
        for upgrader, count in upgraders.items():
            speed_pos += SPEED_POSITIVE.get(upgrader, 0) * count
            speed_neg += SPEED_NEGATIVE.get(upgrader, 0) * count
            power_pos += POWER_POSITIVE.get(upgrader, 0) * count
            power_neg += POWER_NEGATIVE.get(upgrader, 0) * count
        self.SetSpeedRelative(speed_pos / speed_neg)
        self._power_cost_relative = power_pos / power_neg


class BatchWorkControl(UpgradeControl):
    """按 SPControl 的扣电顺序合并加工刻；子类在 FinishBatch 提交一次产出。"""

    def GetEnergyTransferLimits(self, period_ticks):
        self.handler.FlushSlowTicks()
        return super(BatchWorkControl, self).GetEnergyTransferLimits(period_ticks)

    def AdvanceWorkTicks(self, elapsed_ticks):
        while elapsed_ticks and self.IsActive():
            if self.ticks_left <= 0:
                # 完工检查也扣一次电，然后在同一模拟刻开始下一批。
                if not self.ProcessOnce():
                    return
                self.FinishBatch()
                continue
            steps = elapsed_ticks
            if self.reduce_ticks > 0:
                steps = min(steps, int(ceil(self.ticks_left / float(self.reduce_ticks))))
            paid = self.PayWorkTicks(steps)
            if not paid:
                return
            self.ticks_left -= paid * self.reduce_ticks
            elapsed_ticks -= paid
        if self.IsActive() and self.reduce_ticks > 0:
            remaining = max(0, int(ceil(self.ticks_left / float(self.reduce_ticks))))
            self.handler.LimitSlowTickDelay(remaining + 1)

    def FinishBatch(self):
        pass
