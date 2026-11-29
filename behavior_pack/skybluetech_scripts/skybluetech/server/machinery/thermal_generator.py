# coding=utf-8
from math import ceil

from skybluetech_scripts.tooldelta.define.item import Item

from ...common.define import flags
from ...common.define.id_enum import Machinery
from ...common.machinery_def.thermal_generator import (
    FUEL_SECONDS_MAP,
    K_BURN_SEC_LEFT,
    K_MAX_BURN_SEC,
    STORE_RF_MAX,
    TICK_POWER,
)
from .basic import (
    BaseGenerator,
    GUIControl,
    ItemContainer,
    WorkRenderer,
)
from .core import RegisterMachine
from .core import slow_ticking

SECOND_PER_TICK = 0.05

BURN_SYNC_TICKS = 20  # 燃烧余量 bdata 同步间隔(1秒); 燃料耗尽/重新加料时立即同步


@RegisterMachine
class ThermalGenerator(WorkRenderer, GUIControl, ItemContainer, BaseGenerator):
    block_name = Machinery.THERMAL_GENERATOR
    store_rf_max = STORE_RF_MAX
    energy_io_mode = (1, 1, 1, 1, 1, 1)
    item_input_slots = (0,)

    def __init__(self, dim, x, y, z, block_entity_data):
        super(ThermalGenerator, self).__init__(dim, x, y, z, block_entity_data)
        self._burn_sync_tick = 0
        self._burn_seconds_left_mem = self.bdata[K_BURN_SEC_LEFT] or 0
        self.is_burning = self.burn_seconds_left > 0
        if self.IsActive() and self.is_burning:
            self.SetOutputPower(TICK_POWER)
        else:
            self.SetOutputPower(0)
        self.handler.UnsubscribeOnTicking(self._base_generator_on_ticking)
        self.handler.SubscribeOnSlowTicking(self._thermal_generator_on_ticking)
        self.handler.SubscribeOnSlotUpdate(self._thermal_generator_on_slot_update)


    def _thermal_generator_on_ticking(self, elapsed_ticks=1):
        while elapsed_ticks:
            if not self.IsActive():
                self._base_generator_on_ticking()
                return
            remaining = self.burn_seconds_left
            if remaining > 0:
                burn_ticks = int(ceil(round(remaining / SECOND_PER_TICK, 7)))
                step = min(elapsed_ticks, max(1, burn_ticks))
                self.GeneratePower(self.output_power * step)
                self._burn_sync_tick += step
                self.burn_seconds_left = max(0.0, round(remaining - step * SECOND_PER_TICK, 9))
                elapsed_ticks -= step
            else:
                elapsed_ticks -= 1
            if self.burn_seconds_left <= 0:
                self.is_burning = False
                self.next_burn()

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        return item.newItemName != "minecraft:lava_bucket" and (
            item.id in FUEL_SECONDS_MAP or item.GetBasicInfo().fuelDuration > 0
        )

    def _thermal_generator_on_slot_update(self, slot_pos):
        # type: (int) -> None
        self.next_burn()


    def next_burn(self):
        if self.is_burning:
            return
        mainSlotItem = self.GetSlotItem(0)
        if mainSlotItem is None:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)
            return False
        burnTime = (
            FUEL_SECONDS_MAP.get(mainSlotItem.id)
            or mainSlotItem.GetBasicInfo().fuelDuration
        )
        if burnTime <= 0:
            return
        self.burn_seconds_left = burnTime
        self.max_burn_seconds = burnTime
        mainSlotItem.count -= 1
        self.SetSlotItem(0, mainSlotItem)
        self.is_burning = True
        self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)
        self.SetOutputPower(TICK_POWER)
        return True

    @property
    def burn_seconds_left(self):
        # type: () -> float
        return self._burn_seconds_left_mem

    @burn_seconds_left.setter
    def burn_seconds_left(self, value):
        # type: (float) -> None
        "低频模式逐窗口保存余量，普通模式按燃料边界和 BURN_SYNC_TICKS 保存。"
        if (
            (self.use_global_tick and slow_ticking.enabled)
            or value <= 0
            or value > self._burn_seconds_left_mem
            or self._burn_sync_tick >= BURN_SYNC_TICKS
        ):
            self.bdata[K_BURN_SEC_LEFT] = value
            self._burn_sync_tick = 0
        self._burn_seconds_left_mem = value

    @property
    def max_burn_seconds(self):
        # type: () -> float
        return self.bdata[K_MAX_BURN_SEC] or 1

    @max_burn_seconds.setter
    def max_burn_seconds(self, value):
        # type: (float) -> None
        self.bdata[K_MAX_BURN_SEC] = value
