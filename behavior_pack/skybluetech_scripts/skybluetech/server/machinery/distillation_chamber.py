# coding=utf-8

from ...common.define import flags
from skybluetech_scripts.skybluetech.common.define.facing import RelFacEnum
from ...common.define.id_enum import Machinery
from ...common.machinery_def.distillation_chamber import (
    CHAMBER_HEAT_CAPACITY,
    INPUT_MAX_VOLUME,
    K_OUTPUT_RATE,
    OUTPUT_MAX_VOLUME,
    DistillationChamberRecipe,
)
from ...common.machinery_def.distillation_chamber import (
    recipes as Recipes,
)
from .basic import (
    GUIControl,
    HeatCtrl,
    ItemContainer,
    MultiFluidContainer,
)
from .core import RegisterMachine
from .basic.multi_fluid_container import FluidSlotServer
from skybluetech_scripts.skybluetech.server.machinery.utils.distillation import (
    advance_distillation, remaining_feed,
)

TICKS_PER_SECOND = 20

recipes_collection = {}  # type: dict[str, list[DistillationChamberRecipe]]
for recipe in Recipes:
    recipes_collection.setdefault(recipe.collection_name, []).append(recipe)

# 停机原因互斥，尚在累积进度时保持运行。
IDLE_FLAGS = (
    flags.DEACTIVE_FLAG_NO_INPUT,
    flags.DEACTIVE_FLAG_NO_RECIPE,
    flags.DEACTIVE_FLAG_FLUID_FULL,
    flags.DEACTIVE_FLAG_FLUID_NOT_MATCH,
)


@RegisterMachine
class DistillationChamber(ItemContainer, GUIControl, MultiFluidContainer, HeatCtrl):
    block_name = Machinery.DISTILLATION_CHAMBER
    heat_faces_follow_rotation = False
    heat_input_faces = (RelFacEnum.DOWN,)
    is_non_energy_machine = True
    heat_capacity = CHAMBER_HEAT_CAPACITY
    item_input_slots = ()
    # 保留旧容器的五个槽位供管道取回误存物品；本机不接收物品或升级。
    item_output_slots = (0, 1, 2, 3, 4)
    # 本机热容远大于默认值, 产油扣热才不会把仓温踹穿, 见 CHAMBER_HEAT_CAPACITY
    fluid_io_fix_mode = 0
    fluid_input_slots = (0,)
    fluid_output_slots = (1,)
    fluid_slot_max_volumes = {0: INPUT_MAX_VOLUME, 1: OUTPUT_MAX_VOLUME}

    def __init__(self, dim, x, y, z, block_entity_data):
        super(DistillationChamber, self).__init__(dim, x, y, z, block_entity_data)
        self.locked_recipe_idx = None
        self.output_rate = 0
        self._produce_accum = 0.0
        self._tick_counter = 0
        self.handler.SubscribeOnTicking(self._distillation_chamber_on_ticking)
        self.handler.SubscribeOnSync(self._distillation_chamber_on_sync)
        self.CallSync()


    def _distillation_chamber_on_ticking(self):
        self.set_idle_reason(self.work_once())
        self._tick_counter += 1
        if self._tick_counter >= TICKS_PER_SECOND:
            self.output_rate = self._produce_accum
            self._produce_accum = 0.0
            self._tick_counter = 0
            self.CallSync()

    def _distillation_chamber_on_sync(self):
        # type: () -> None
        self.bdata[K_OUTPUT_RATE] = self.output_rate

    def IsValidInput(self, slot, item):
        return False

    def IsValidFluidInput(self, slot, fluid_id):
        # type: (int, str) -> bool
        return fluid_id in recipes_collection

    def set_idle_reason(self, reason):
        # type: (int) -> None
        "仅在停机原因变化时更新状态灯与提示圈。"
        for flag in IDLE_FLAGS:
            self.UpdateDeactiveFlag(flag, flag == reason)

    def work_once(self):
        # type: () -> int
        "尝试蒸馏一次，返回停机原因，0 表示已推进或完成加工。"
        in_fluid = self.fluids[0]
        out_fluid = self.fluids[1]
        input_fluid_id = in_fluid.fluid_id
        if input_fluid_id is None:
            return flags.DEACTIVE_FLAG_NO_INPUT
        rcps = recipes_collection.get(input_fluid_id)
        if rcps is None:
            return flags.DEACTIVE_FLAG_NO_RECIPE
        if self.locked_recipe_idx is None:
            for idx, rcp in enumerate(rcps):
                # 最高计算温度等于满速温度时封顶吞吐，仍允许高温开机。
                if (
                    self.kelvin > rcp.min_temperature
                    and (self.kelvin < rcp.max_temperature
                         or rcp.max_temperature == rcp.fit_temperature)
                ):
                    reason = self.work_with_recipe(rcp, in_fluid, out_fluid)
                    self.locked_recipe_idx = idx
                    return reason
            return flags.DEACTIVE_FLAG_NO_RECIPE
        rcp = rcps[self.locked_recipe_idx]
        if self.kelvin > rcp.min_temperature:
            return self.work_with_recipe(rcp, in_fluid, out_fluid)
        return flags.DEACTIVE_FLAG_NO_RECIPE

    def work_with_recipe(self, rcp, in_fluid, out_fluid):
        # type: (DistillationChamberRecipe, FluidSlotServer, FluidSlotServer) -> int
        rate = rcp.evaluate(self.kelvin)
        if rate is None:
            return flags.DEACTIVE_FLAG_NO_RECIPE
        available_heat = self.heat_value
        if rcp.max_temperature == rcp.fit_temperature:
            available_heat -= self.heat_capacity * rcp.min_temperature
        reason, plan = advance_distillation(
            self, rcp, rate, in_fluid, (out_fluid,), available_heat
        )
        if plan is None:
            return reason
        input_fluid_id = in_fluid.fluid_id
        produce = plan.output_volumes[0]
        in_fluid.volume = remaining_feed(rcp, in_fluid.volume, plan)
        self._produce_accum += produce
        self.heat_value -= plan.heat_cost
        self.OutputFluid(rcp.produce_matter, produce, 1, True)
        self._on_reduced_fluid(0, input_fluid_id, plan.feed_volume, True)
        return 0
