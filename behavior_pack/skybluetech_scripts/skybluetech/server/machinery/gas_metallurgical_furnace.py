# coding=utf-8
from ...common.define.id_enum import GasMetallurgicalFurnace as ids
from ...common.machinery_def import gas_metallurgical_furnace as definition
from .basic import MultiBlockStructure, MultiFluidContainer, Processor
from .basic.multiblock_processing_ports import MultiblockProcessingPorts
from .basic.slot_reads import accepts_slot_reads
from .core import RegisterMachine
from .interfaces import (
    EnergyInputInterface,
    FluidInputInterface,
    FluidOutputInterface,
    ItemInputInterface,
    ItemOutputInterface,
)

FLUID_INPUTS = (
    (ids.IO_GAS_INPUT, 0),
    (ids.IO_GAS_INPUT_AUXILIARY, 1),
    (ids.IO_FLUID_INPUT, 2),
)
FLUID_OUTPUTS = (
    (ids.IO_GAS_OUTPUT, 3),
    (ids.IO_FLUID_OUTPUT, 4),
)
PORTS = (
    (ids.IO_ENERGY_INPUT, EnergyInputInterface),
    (ids.IO_ITEM_INPUT, ItemInputInterface),
    (ids.IO_ITEM_OUTPUT, ItemOutputInterface),
) + tuple((p, FluidInputInterface) for p, _ in FLUID_INPUTS) + tuple(
    (p, FluidOutputInterface) for p, _ in FLUID_OUTPUTS
)
for port_id, interface in PORTS:
    interface.AddExtraMachineId(port_id)


@RegisterMachine
class GasMetallurgicalFurnace(
    MultiblockProcessingPorts,
    Processor,
    MultiFluidContainer,
    MultiBlockStructure,
):
    block_name = ids.CONTROLLER
    structure_palette = definition.STRUCTURE_PALETTE
    allow_unconfigured_structure = True
    functional_block_ids = frozenset(port_id for port_id, _ in PORTS)
    ports = PORTS
    fluid_inputs_by_port = FLUID_INPUTS
    fluid_outputs_by_port = FLUID_OUTPUTS
    item_input_port = ids.IO_ITEM_INPUT
    item_output_port = ids.IO_ITEM_OUTPUT
    store_rf_max = definition.STORE_RF_MAX
    recipes = definition.recipes
    process_item = process_fluid = True
    item_input_slots = (0,)
    item_output_slots = (1,)
    item_input_slots_by_face = {}
    item_output_slots_by_face = {}
    energy_io_mode = (2,) * 6
    fluid_input_slots = (0, 1, 2)
    fluid_output_slots = (3, 4)
    fluid_slot_max_volumes = definition.FLUID_SLOT_MAX_VOLUMES
    upgrade_slots = 0
    allow_upgraders = frozenset()

    def __init__(self, dim, x, y, z, block_entity_data):
        super(GasMetallurgicalFurnace, self).__init__(dim, x, y, z, block_entity_data)
        self.bdata[definition.K_TEMPLATE_READY] = self.structure_palette is not None
        self._init_ios()

    @accepts_slot_reads
    def get_recipe(self, slot_reads=None):
        idx, recipe = super(GasMetallurgicalFurnace, self).get_recipe(slot_reads=slot_reads)
        recipe_id = recipe.recipe_id if recipe else ""
        if self.bdata[definition.K_RECIPE_ID] != recipe_id:
            self.bdata[definition.K_RECIPE_ID] = recipe_id
        return idx, recipe
