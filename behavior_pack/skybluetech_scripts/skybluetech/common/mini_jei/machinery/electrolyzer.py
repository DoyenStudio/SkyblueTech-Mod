# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import Machinery
from skybluetech_scripts.skybluetech.common.mini_jei.machinery.define import (
    CategoryType,
    Input,
    MachineRecipe,
    Output,
    SlotRule,
)


class ElectrolyzerRecipe(MachineRecipe):
    recipe_icon_id = Machinery.ELECTROLYZER
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.FLUID: {
            0: SlotRule(required=True, max_count=2000, integer_only=False),
        },
        CategoryType.ITEM: {
            0: SlotRule(max_count=64),
        },
    }
    output_slot_rules = {
        CategoryType.FLUID: {
            1: SlotRule(max_count=500, integer_only=False),
            2: SlotRule(max_count=500, integer_only=False),
            3: SlotRule(max_count=500, integer_only=False),
        },
        CategoryType.ITEM: {
            1: SlotRule(max_count=64),
            2: SlotRule(max_count=64),
        },
    }
    max_power_cost = 8000

    def __init__(
        self,
        input_fluid,
        input_volume,
        output_fluid1,
        output_volume1,
        output_fluid2,
        output_volume2,
        power_cost,
        tick_duration,
        input_item=None,
        output_item=None,
        byproduct=None,
        output_fluid3=None,
        output_volume3=0,
    ):
        # type: (str, float, str, float, str, float, int, int, Input | None, Output | None, Output | None, str | None, float) -> None
        # Output fluid slots: 1 upper left, 2 upper right, 3 lower (optional).
        inputs = {CategoryType.FLUID: {0: Input(input_fluid, input_volume)}}
        outputs = {CategoryType.FLUID: {
            1: Output(output_fluid1, output_volume1),
            2: Output(output_fluid2, output_volume2),
        }}
        if output_fluid3 is not None:
            if output_volume3 <= 0:
                raise ValueError("output_volume3 must be positive when output_fluid3 is set")
            outputs[CategoryType.FLUID][3] = Output(output_fluid3, output_volume3)
        if input_item is not None:
            inputs[CategoryType.ITEM] = {0: input_item}
        item_outputs = {}
        if output_item is not None:
            item_outputs[1] = output_item
        if byproduct is not None:
            item_outputs[2] = byproduct
        if item_outputs:
            outputs[CategoryType.ITEM] = item_outputs
        MachineRecipe.__init__(
            self,
            inputs,
            outputs,
            power_cost,
            tick_duration,
        )

    @property
    def input_fluid(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.id if f is not None else None

    @property
    def input_volume(self):
        f = (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)
        return f.count if f is not None else 0

    @property
    def output_fluid1(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(1)
        return f.id if f is not None else None

    @property
    def output_volume1(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(1)
        return f.count if f is not None else 0

    @property
    def output_fluid2(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(2)
        return f.id if f is not None else None

    @property
    def output_volume2(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(2)
        return f.count if f is not None else 0

    @property
    def output_fluid3(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(3)
        return f.id if f is not None else None

    @property
    def output_volume3(self):
        f = (self.outputs or {}).get(CategoryType.FLUID, {}).get(3)
        return f.count if f is not None else 0

    @property
    def input_item(self):
        return (self.inputs or {}).get(CategoryType.ITEM, {}).get(0)

    @property
    def output_item(self):
        return (self.outputs or {}).get(CategoryType.ITEM, {}).get(1)

    @property
    def byproduct(self):
        return (self.outputs or {}).get(CategoryType.ITEM, {}).get(2)
