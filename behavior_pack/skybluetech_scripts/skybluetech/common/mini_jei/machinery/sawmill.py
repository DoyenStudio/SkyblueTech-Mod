# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from .define import CategoryType, Input, MachineRecipe, Output, SlotRule


class SawmillRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.SAWMILL
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(required=True, max_count=64),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            1: SlotRule(max_count=64),
            2: SlotRule(max_count=64),
            3: SlotRule(max_count=64),
        },
    }
    max_power_cost = 8800

    def __init__(
        self,
        input_item,  # type: Input
        output_items,  # type: dict[int, Output]
        power_cost,  # type: int
        tick_duration,  # type: int
    ):
        # type: (...) -> None
        MachineRecipe.__init__(
            self,
            {CategoryType.ITEM: {0: input_item}},
            {CategoryType.ITEM: output_items},
            power_cost,
            tick_duration,
        )

    @property
    def input_item(self):
        return (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)

    @property
    def output_items(self):
        return (self.outputs or {}).get(CategoryType.ITEM, {})
