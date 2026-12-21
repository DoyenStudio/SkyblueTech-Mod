# coding=utf-8
from ...define.id_enum import Machinery
from ..core import CategoryType, Input
from .define import GeneratorRecipe, SlotRule


class OilFuelGeneratorRecipe(GeneratorRecipe):
    recipe_icon_id = Machinery.OILFUEL_GENERATOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=2000, integer_only=False),
        },
    }
    output_slot_rules = {}
    max_output_entries = 0
    max_output_power = 16000

    def __init__(
        self,
        input_fluid_id,  # type: str
        input_fluid_volume,  # type: float
        output_power,  # type: int
        tick_duration,  # type: int
    ):
        GeneratorRecipe.__init__(
            self,
            {CategoryType.FLUID: {0: Input(input_fluid_id, input_fluid_volume)}},
            output_power,
            tick_duration,
        )
