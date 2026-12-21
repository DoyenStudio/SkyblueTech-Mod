# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule

MC_METAL = {"copper", "iron", "gold"}


class FluidCondenserRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.FLUID_CONDENSER
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=1000, integer_only=False),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(required=True, max_count=64),
        },
    }
    max_power_cost = 8800

    def __init__(
        self,
        input_fluid,  # type: str
        input_fluid_volume,  # type: float
        output_item,  # type: str
        output_item_count,  # type: int
        power_cost,  # type: int
        tick_duration,  # type: int
    ):
        MachineRecipe.__init__(
            self,
            {CategoryType.FLUID: {0: Input(input_fluid, input_fluid_volume)}},
            {CategoryType.ITEM: {0: Output(output_item, output_item_count)}},
            power_cost,
            tick_duration,
        )

    @property
    def input_fluid(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else ""

    @property
    def input_fluid_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def output_item(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(0)
        return out.id if out is not None else ""

    @property
    def output_item_count(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(0)
        return out.count if out is not None else 0


def recipe_molten2ingot(
    metal_id, power_cost=80, tick_duration=180,
):
    # type: (str, int, int) -> FluidCondenserRecipe
    return FluidCondenserRecipe(
        "skybluetech:molten_" + metal_id,
        144,
        ("minecraft:" if metal_id in MC_METAL else "skybluetech:")
        + metal_id
        + "_ingot",
        1,
        power_cost,
        tick_duration,
    )
