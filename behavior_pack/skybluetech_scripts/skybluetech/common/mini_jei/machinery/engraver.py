# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum import machinery

from .define import CategoryType, Input, MachineRecipe, Output, SlotRule

OUTPUT_SLOT = 4


class EngraverRecipe(MachineRecipe):
    recipe_icon_id = machinery.Machinery.ENGRAVER
    allow_player_custom = True
    input_slot_rules = {
        CategoryType.ITEM: {
            0: SlotRule(max_count=64),
            1: SlotRule(max_count=64),
            2: SlotRule(max_count=64),
            3: SlotRule(max_count=64),
        },
        CategoryType.FLUID: {
            0: SlotRule(max_count=1500, integer_only=False),
            1: SlotRule(max_count=1500, integer_only=False),
        },
    }
    output_slot_rules = {
        CategoryType.ITEM: {
            OUTPUT_SLOT: SlotRule(required=True, max_count=64),
        },
    }
    max_power_cost = 16000

    def __init__(
        self,
        item_inputs,  # type: dict[int, Input]
        fluid_input,  # type: Input
        output_item_id,  # type: str
        output_count,  # type: int
        power_cost,  # type: int
        tick_duration,  # type: int
        extra_fluid_input=None,  # type: Input | None
    ):
        # type: (...) -> None
        inputs = {CategoryType.ITEM: dict(item_inputs)}
        fluid_inputs = {0: fluid_input}  # type: dict[int, Input]
        if extra_fluid_input is not None:
            fluid_inputs[1] = extra_fluid_input
        inputs[CategoryType.FLUID] = fluid_inputs
        MachineRecipe.__init__(
            self,
            inputs,
            {CategoryType.ITEM: {OUTPUT_SLOT: Output(output_item_id, output_count)}},
            power_cost,
            tick_duration,
        )

    @property
    def item_inputs(self):
        return (self.inputs or {}).get(CategoryType.ITEM, {})

    @property
    def fluid_input(self):
        return (self.inputs or {}).get(CategoryType.FLUID, {}).get(0)

    @property
    def extra_fluid_input(self):
        return (self.inputs or {}).get(CategoryType.FLUID, {}).get(1)

    @property
    def output_item_id(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(OUTPUT_SLOT)
        return out.id if out is not None else ""

    @property
    def output_count(self):
        out = (self.outputs or {}).get(CategoryType.ITEM, {}).get(OUTPUT_SLOT)
        return out.count if out is not None else 0
