# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import Machinery
from skybluetech_scripts.skybluetech.common.mini_jei.machinery.define import (
    CategoryType,
    MachineRecipe,
    SlotRule,
)


class FlotationMachineRecipe(MachineRecipe):
    recipe_icon_id = Machinery.FLOTATION_MACHINE
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(max_count=64),
        },
        CategoryType.FLUID: {
            0: SlotRule(max_count=8000, integer_only=False),
            1: SlotRule(max_count=8000, integer_only=False),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            1: SlotRule(max_count=64),
            2: SlotRule(max_count=64),
        },
        CategoryType.FLUID: {
            2: SlotRule(max_count=8000, integer_only=False),
        },
    }
    max_power_cost = 32000
