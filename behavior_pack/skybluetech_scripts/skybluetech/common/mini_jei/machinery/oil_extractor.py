# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule


class OilExtractorRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.OIL_EXTRACTOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {0: SlotRule(required=True, max_count=64)},
    }
    output_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=1000, integer_only=False),
        },
    }
    max_power_cost = 8000

    def __init__(
        self,
        input_item_id,  # type: str
        output_fluid_id,  # type: str
        output_fluid_volume,  # type: float
        power_cost,  # type: int
        tick_duration,  # type: int
    ):
        MachineRecipe.__init__(
            self,
            {CategoryType.ITEM: {0: Input(input_item_id, 1)}},
            {CategoryType.FLUID: {0: Output(output_fluid_id, output_fluid_volume)}},
            power_cost,
            tick_duration,
        )

    @property
    def input_item_id(self):
        item = (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)
        return item.id if item is not None else ""

    @property
    def output_fluid_id(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else ""

    @property
    def output_fluid_volume(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0
