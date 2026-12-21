# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from ..core import CategoryType, Input, Output
from .define import GeneratorRecipe, SlotRule


class RedstoneGeneratorRecipe(GeneratorRecipe):
    recipe_icon_id = machinery.Machinery.REDSTONE_GENERATOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(required=True, max_count=64),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            1: SlotRule(max_count=64),
        },
    }
    max_output_power = 14400

    def __init__(
        self,
        input_item_id,  # type: str
        output_item_id,  # type: str
        output_item_count,  # type: int
        output_power,  # type: int
        tick_duration,  # type: int
    ):
        GeneratorRecipe.__init__(
            self,
            {CategoryType.ITEM: {0: Input(input_item_id)}},
            output_power,
            tick_duration,
            outputs={CategoryType.ITEM: {1: Output(output_item_id, output_item_count)}},
        )

    @property
    def input_item_id(self):
        item = (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)
        return item.id if item is not None else ""

    @property
    def output_item_id(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.id if out is not None else None

    @property
    def output_item_count(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.count if out is not None else 0
