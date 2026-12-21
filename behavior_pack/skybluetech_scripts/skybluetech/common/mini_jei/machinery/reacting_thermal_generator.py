# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from ..core import CategoryType, Input, Output
from .define import GeneratorRecipe, SlotRule


class ReactingThermalGeneratorRecipe(GeneratorRecipe):
    recipe_icon_id = machinery.Machinery.REACTING_THERMAL_GENERATOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(required=True, max_count=64),
        },
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=1000, integer_only=False),
        },
    }
    output_slot_rules = {
        CategoryType.FLUID: {
            1: SlotRule(max_count=1000, integer_only=False),
        },
    }
    max_output_power = 14400

    def __init__(
        self,
        input_item_id,  # type: str
        input_fluid_id,  # type: str
        input_fluid_volume,  # type: float
        output_fluid_id,  # type: str
        output_fluid_volume,  # type: float
        output_power,  # type: int
        tick_duration,  # type: int
    ):
        GeneratorRecipe.__init__(
            self,
            {
                CategoryType.ITEM: {0: Input(input_item_id)},
                CategoryType.FLUID: {0: Input(input_fluid_id, input_fluid_volume)},
            },
            output_power,
            tick_duration,
            outputs={
                CategoryType.FLUID: {1: Output(output_fluid_id, output_fluid_volume)}
            },
        )

    @property
    def input_item_id(self):
        item = (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)
        return item.id if item is not None else ""

    @property
    def input_fluid_id(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else ""

    @property
    def input_fluid_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def output_fluid_id(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(1)
        return f.id if f is not None else None

    @property
    def output_fluid_volume(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(1)
        return f.count if f is not None else 0
