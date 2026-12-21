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


class AlloyFurnaceRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.ALLOY_FURNACE
    allow_player_custom = True
    input_unordered_rules = {
        CategoryType.ITEM: (
            UnorderedSlotGroupRule(
                (0, 1, 2, 3),
                min_entries=1,
                max_entries=4,
                entry_rule=SlotRule(max_count=64),
                mode="always",
            ),
        ),
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            4: SlotRule(max_count=64),
            5: SlotRule(max_count=64),
        },
    }
    max_power_cost = 8800

    def __init__(
        self, item_inputs, item_outputs, power_cost, tick_duration,
    ):
        # type: (dict[int, Input], dict[int, Output], int, int) -> None
        MachineRecipe.__init__(
            self,
            outputs={CategoryType.ITEM: item_outputs},
            power_cost=power_cost,
            tick_duration=tick_duration,
            inputs_unordered={
                CategoryType.ITEM: {
                    (0, 1, 2, 3): [item_inputs[slot] for slot in sorted(item_inputs)],
                },
            },
        )

    @property
    def item_inputs(self):
        # type: () -> dict[int, Input]
        entries = (self.inputs_unordered or {}).get(CategoryType.ITEM, {}).get((0, 1, 2, 3), ())
        return dict(enumerate(entries))

    @property
    def item_outputs(self):
        # type: () -> dict[int, Output]
        return (self.outputs or {}).get(CategoryType.ITEM, {})


def gen_preset_recipe(
    power_cost,  # type: int
    tick_duration,  # type: int
):
    def generate_recipe(
        inputs,  # type: dict[int, Input]
        outputs,  # type: dict[int, Output]
    ):
        return AlloyFurnaceRecipe(
            inputs, outputs, power_cost, tick_duration,
        )

    return generate_recipe
