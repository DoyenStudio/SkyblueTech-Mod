# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery
from ..core import CategoryType, Input, Output
from .define import GeneratorRecipe, SlotRule


class GasBurningGeneratorRecipe(GeneratorRecipe):
    recipe_icon_id = machinery.Machinery.GAS_BURNING_GENERATOR
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=2000, integer_only=False),
            2: SlotRule(max_count=2000, integer_only=False),
        },
    }
    output_slot_rules = {
        CategoryType.FLUID: {
            1: SlotRule(max_count=2000, integer_only=False),
        },
    }
    default_tick_duration = 1
    max_output_power = 28800

    def __init__(
        self,
        gas_id,  # type: str
        once_burning_volume,  # type: float
        output_power,  # type: int
        output_gas_id=None,  # type: str | None
        output_gas_volume=0,  # type: float
        second_gas_id=None,  # type: str | None
        second_burning_volume=0,  # type: float
        tick_duration=1,  # type: int
    ):
        inputs = {CategoryType.FLUID: {0: Input(gas_id, once_burning_volume)}}
        if second_gas_id is not None:
            if second_burning_volume <= 0:
                raise ValueError("second_burning_volume must be positive")
            inputs[CategoryType.FLUID][2] = Input(second_gas_id, second_burning_volume)
        elif second_burning_volume != 0:
            raise ValueError("second_gas_id is required for a second input")
        outputs = (
            {CategoryType.FLUID: {1: Output(output_gas_id, output_gas_volume)}}
            if output_gas_id is not None
            else None
        )
        GeneratorRecipe.__init__(
            self,
            inputs,
            output_power,
            tick_duration,
            outputs,
        )

    @property
    def gas_id(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else None

    @property
    def once_burning_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def output_gas_id(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(1)
        return f.id if f is not None else None

    @property
    def output_gas_volume(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(1)
        return f.count if f is not None else 0

    @property
    def second_gas_id(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(2)
        return f.id if f is not None else None

    @property
    def second_burning_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(2)
        return f.count if f is not None else 0
