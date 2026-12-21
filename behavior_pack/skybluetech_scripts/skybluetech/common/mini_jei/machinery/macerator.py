# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule


class MaceratorRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.MACERATOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {0: SlotRule(required=True, max_count=64)},
    }
    output_slot_rules = {
        CategoryType.ITEM: {1: SlotRule(required=True, max_count=64)},
    }
    max_power_cost = 8800

    def __init__(
        self, input_id, output_id, output_count, power_cost, tick_duration,
    ):
        # type: (Input, str, int, int, int) -> None
        MachineRecipe.__init__(
            self,
            {CategoryType.ITEM: {0: input_id}},
            {CategoryType.ITEM: {1: Output(output_id, output_count)}},
            power_cost,
            tick_duration,
        )

    @property
    def input_id(self):
        return (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)

    @property
    def output_id(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.id if out is not None else ""

    @property
    def output_count(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)
        return out.count if out is not None else 0


def gen_preset_recipe(
    power_cost,  # type: int
    tick_duration,  # type: int
):
    def generate_recipe(
        input,  # type: str
        input_count,  # type: int
        output,  # type: str
        output_count,  # type: int
    ):
        return MaceratorRecipe(
            Input(input, input_count), output, output_count, power_cost, tick_duration,
        )

    return generate_recipe


def gen_tagged_preset_recipe(
    power_cost,  # type: int
    tick_duration,  # type: int
):
    def generate_recipe(
        input,  # type: str
        input_count,  # type: int
        output,  # type: str
        output_count,  # type: int
    ):
        return MaceratorRecipe(
            Input(input, input_count, is_tag=True),
            output,
            output_count,
            power_cost,
            tick_duration,
        )

    return generate_recipe
