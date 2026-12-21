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


class MetalPressRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.METAL_PRESS
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(max_count=1000, integer_only=False),
        },
    }
    input_unordered_rules = {
        CategoryType.ITEM: (
            UnorderedSlotGroupRule(
                (0, 6, 7, 8),
                min_entries=1,
                max_entries=4,
                # 模具类输入（如压印模）以 count=0 声明不消耗，但至少需 1 项被消耗输入。
                entry_rule=SlotRule(min_count=0, max_count=64),
                mode="always",
            ),
        ),
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            1: SlotRule(required=True, max_count=64),
        },
    }
    min_consumed_inputs = 1
    max_power_cost = 8800

    def __init__(
        self,
        input_fluid_id,  # type: str
        input_volume,  # type: float
        input_items,  # type: list[Input]
        output_item_id,  # type: str
        output_count,  # type: int
        power_cost,  # type: int
        tick_duration,  # type: int
    ):
        MachineRecipe.__init__(
            self,
            {
                CategoryType.FLUID: {0: Input(input_fluid_id, input_volume)},
            },
            {CategoryType.ITEM: {1: Output(output_item_id, output_count)}},
            power_cost,
            tick_duration,
            inputs_unordered={CategoryType.ITEM: {(0, 6, 7, 8): input_items}},
        )

    @property
    def input_fluid_id(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else None

    @property
    def input_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def input_items(self):
        return list((self.inputs_unordered or {}).get(CategoryType.ITEM, {}).get((0, 6, 7, 8), ()))

    @property
    def output_item_id(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.id if out is not None else ""

    @property
    def output_count(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.count if out is not None else 0
