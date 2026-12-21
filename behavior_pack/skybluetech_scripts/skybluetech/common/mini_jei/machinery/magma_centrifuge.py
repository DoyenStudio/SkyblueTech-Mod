# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule


class MagmaCentrifugeRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.MAGMA_CENTRIFUGE
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=2000, integer_only=False),
        },
    }
    output_slot_rules = {
        CategoryType.FLUID: {
            slot: SlotRule(max_count=500, integer_only=False)
            for slot in (1, 2, 3, 4, 5, 6)
        },
    }
    max_power_cost = 8800

    def __init__(
        self, input_fluid, input_volume, output_fluids, power_cost, tick_duration,
    ):
        # type: (str, float, dict[int, Output], int, int) -> None
        MachineRecipe.__init__(
            self,
            {CategoryType.FLUID: {0: Input(input_fluid, input_volume)}},
            {CategoryType.FLUID: output_fluids},
            power_cost,
            tick_duration,
        )

    @property
    def input_fluid(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else ""

    @property
    def input_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def output_fluids(self):
        return (self.outputs or {}).get(CategoryType.FLUID, {})
