# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule

TAG_DUST_BLOCK = "dust_block"


class MixerRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.MIXER
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=2000, integer_only=False),
        },
        CategoryType.ITEM: {
            0: SlotRule(required=True, max_count=64),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            1: SlotRule(required=True, max_count=64),
        },
    }
    max_power_cost = 8800

    def __init__(
        self,
        input_fluid_id,  # type: str
        input_volume,  # type: float
        input_item_id,  # type: str
        input_count,  # type: int
        output_item_id,  # type: str
        output_count,  # type: int
        power_cost,  # type: int
        tick_duration,  # type: int
    ):
        MachineRecipe.__init__(
            self,
            {
                CategoryType.ITEM: {0: Input(input_item_id, input_count)},
                CategoryType.FLUID: {0: Input(input_fluid_id, input_volume)},
            },
            {CategoryType.ITEM: {1: Output(output_item_id, output_count)}},
            power_cost,
            tick_duration,
        )

    @property
    def input_fluid_id(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else ""

    @property
    def input_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def input_item_id(self):
        item = (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)
        return item.id if item is not None else ""

    @property
    def input_count(self):
        item = (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)
        return item.count if item is not None else 0

    @property
    def output_item_id(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.id if out is not None else ""

    @property
    def output_count(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.count if out is not None else 0
