# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import (
    CategoryType,
    Input,
    MachineRecipe,
    Output,
    SlotRule,
    UnorderedSlotGroupRule,
)


class CompressorRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.COMPRESSOR
    allow_player_custom = True
    input_unordered_rules = {
        CategoryType.ITEM: (
            UnorderedSlotGroupRule(
                (0, 1, 2),
                min_entries=1,
                max_entries=3,
                entry_rule=SlotRule(max_count=64),
                mode="single_only",
            ),
        ),
    }
    output_slot_rules = {
        CategoryType.ITEM: {3: SlotRule(required=True, max_count=64)},
    }
    max_power_cost = 8800

    def __init__(
        self, input_items, output_item, power_cost, tick_duration,
    ):
        # type: (dict[int, Input], Output, int, int) -> None
        # 单材料可放入任一输入槽，也可跨槽凑齐数量；多材料保留固定槽要求。
        unordered = len(input_items) == 1
        MachineRecipe.__init__(
            self,
            None if unordered else {CategoryType.ITEM: input_items},
            {CategoryType.ITEM: {3: output_item}},
            power_cost,
            tick_duration,
            inputs_unordered={
                CategoryType.ITEM: {(0, 1, 2): list(input_items.values())},
            } if unordered else None,
        )

    @property
    def input_items(self):
        # type: () -> dict[int, Input]
        unord = (self.inputs_unordered or {}).get(CategoryType.ITEM, {}).get((0, 1, 2))
        if unord:
            return dict(enumerate(unord))
        return dict((self.inputs or {}).get(CategoryType.ITEM, {}))

    @property
    def output_item(self):
        return (self.outputs or {}).get(CategoryType.ITEM, {}).get(3)


def gen_preset_recipe(
    power_cost,  # type: int
    tick_duration,  # type: int
):
    def generate_recipe(
        input,  # type: str
        output,  # type: str
    ):
        return CompressorRecipe(
            {0: Input(input)}, Output(output), power_cost, tick_duration,
        )

    return generate_recipe


def gen_preset_tagged_recipe(
    power_cost,  # type: int
    tick_duration,  # type: int
):
    def generate_recipe(
        input,  # type: str
        output,  # type: str
    ):
        return CompressorRecipe(
            {0: Input(input, is_tag=True)}, Output(output), power_cost, tick_duration,
        )

    return generate_recipe
