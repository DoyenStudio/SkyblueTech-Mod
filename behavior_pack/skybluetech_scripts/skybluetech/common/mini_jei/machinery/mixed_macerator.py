# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule


class MixedMaceratorRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.MIXED_MACERATOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(max_count=64),
            1: SlotRule(max_count=64),
            2: SlotRule(max_count=64),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            3: SlotRule(required=True, max_count=64),
        },
    }
    max_power_cost = 14400

    def __init__(
        self, input_items, output_item, power_cost, tick_duration,
    ):
        # type: (dict[int, Input], Output, int, int) -> None
        MachineRecipe.__init__(
            self,
            {CategoryType.ITEM: input_items},
            {CategoryType.ITEM: {3: output_item}},
            power_cost,
            tick_duration,
        )

    @property
    def input_items(self):
        return (self.inputs or {}).get(CategoryType.ITEM, {})

    @property
    def output_item(self):
        return (self.outputs or {}).get(CategoryType.ITEM, {}).get(3)


def gen_preset_recipe(
    power_cost,  # type: int
    tick_duration,  # type: int
):
    def generate_recipe(
        input0,  # type: str
        input1,  # type: str
        input2,  # type: str
        output,  # type: str
    ):
        return MixedMaceratorRecipe(
            {
                0: Input(input0),
                1: Input(input1),
                2: Input(input2),
            },
            Output(output),
            power_cost,
            tick_duration,
        )

    return generate_recipe
