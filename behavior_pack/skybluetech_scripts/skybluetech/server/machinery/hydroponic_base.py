# coding=utf-8

from ...common.define.id_enum import Machinery
from ...common.machinery_def.hydroponic_base import (
    FLUID_0_MAX_VOLUME,
    FLUID_1_MAX_VOLUME,
)
from .basic import (
    BaseMachine,
    GUIControl,
    MultiFluidContainer,
)
from .basic.upgrade_control import ItemUpgradeControl
from .core import RegisterMachine

K_GROW_STAGE = "grow_stage"
K_STAGE_GROW_TICKS = "stage_grow_ticks"
WORK_TICK_DELAY = 5
POWER_COST = 4


@RegisterMachine
class HydroponicBase(GUIControl, MultiFluidContainer, ItemUpgradeControl):
    block_name = Machinery.HYDROPONIC_BASE
    is_non_energy_machine = True
    item_input_slots = ()
    item_output_slots = tuple(range(16))
    upgrade_slot_start = 16
    fluid_input_slots = (0, 1)
    fluid_io_mode = (0, 0, 0, 0, 0, 0)
    fluid_slot_max_volumes = {0: FLUID_0_MAX_VOLUME, 1: FLUID_1_MAX_VOLUME}
    fluid_io_fix_mode = -1
    running_power = POWER_COST

    def __init__(self, dim, x, y, z, block_entity_data):
        super(HydroponicBase, self).__init__(dim, x, y, z, block_entity_data)


    def IsValidFluidInput(self, slot, fluid_id):
        # type: (int, str) -> bool
        results = (
            MultiFluidContainer.IsValidFluidInput(self, slot, fluid_id),
            self._hydroponic_base_is_valid_fluid_input(slot, fluid_id),
        )
        return all(results)

    def _hydroponic_base_is_valid_fluid_input(self, slot, fluid_id):
        # type: (int, str) -> bool
        if slot == 0:
            return fluid_id == "minecraft:water"
        return False

    def TakeWater(self, volume):
        # type: (float) -> None
        fluid = self.fluids[0]
        fluid_id = fluid.fluid_id
        orig_volume = fluid.volume
        if fluid_id is None or volume <= 0 or orig_volume <= 0:
            return
        taken = min(orig_volume, volume)
        fluid.volume = orig_volume - taken
        if fluid.volume <= 0:
            fluid.fluid_id = None
        self._on_reduced_fluid(0, fluid_id, taken, True)

    def GetWaterVolume(self):
        # type: () -> float
        return self.fluids[0].volume
