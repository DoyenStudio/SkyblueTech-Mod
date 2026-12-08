# coding=utf-8
from math import ceil

from ...common.define import flags
from ...common.define.id_enum import Acid, Gas, LargeReactionPool as Pool
from ...common.machinery_def import large_reaction_pool as definition
from .basic import HeatCtrl, MultiBlockStructure, MultiFluidContainer, Processor
from .basic.multiblock_processing_ports import MultiblockProcessingPorts
from .basic.slot_reads import accepts_slot_reads
from .core import RegisterMachine
from .interfaces import (
    EnergyInputInterface, FluidInputInterface, FluidOutputInterface, HeatInputInterface,
    ItemInputInterface, ItemOutputInterface,
)
from .utils.achievement import BUILD_LARGE_REACTION_POOL

FLUID_INPUTS = ((Pool.IO_FLUID_INPUT_1, 0), (Pool.IO_FLUID_INPUT_2, 1), (Pool.IO_FLUID_INPUT_3, 3))
FLUID_OUTPUTS = ((Pool.IO_FLUID_OUTPUT_1, 2), (Pool.IO_FLUID_OUTPUT_2, 4))
PORTS = (
    (Pool.IO_ENERGY_INPUT, EnergyInputInterface), (Pool.IO_HEAT_INPUT, HeatInputInterface),
    (Pool.IO_ITEM_INPUT, ItemInputInterface), (Pool.IO_ITEM_OUTPUT, ItemOutputInterface),
) + tuple((p, FluidInputInterface) for p, _ in FLUID_INPUTS) + tuple((p, FluidOutputInterface) for p, _ in FLUID_OUTPUTS)
for port_id, interface in PORTS:
    interface.AddExtraMachineId(port_id)


@RegisterMachine
class LargeReactionPool(
    MultiblockProcessingPorts,
    Processor,
    MultiFluidContainer,
    MultiBlockStructure,
    HeatCtrl,
):
    block_name = Pool.CONTROLLER
    structure_palette = definition.STRUCTURE_PALETTE
    functional_block_ids = frozenset([p for p, _ in PORTS] + [Pool.WINDOW])
    ports = PORTS
    fluid_inputs_by_port = FLUID_INPUTS
    fluid_outputs_by_port = FLUID_OUTPUTS
    item_input_port = Pool.IO_ITEM_INPUT
    item_output_port = Pool.IO_ITEM_OUTPUT
    recipes = definition.recipes
    process_item = process_fluid = True
    item_input_slots = (0,)
    item_output_slots = (1,)
    item_input_slots_by_face = {}
    item_output_slots_by_face = {}
    fluid_input_slots = definition.FLUID_INPUT_SLOTS
    fluid_output_slots = definition.FLUID_OUTPUT_SLOTS
    fluid_slot_max_volumes = definition.FLUID_SLOT_MAX_VOLUMES
    store_rf_max = definition.STORE_RF_MAX
    heat_capacity = 50.0
    heat_input_faces = heat_output_faces = ()
    energy_io_mode = (2,) * 6
    upgrade_slots = 0
    allow_upgraders = frozenset()

    def __init__(self, dim, x, y, z, block_entity_data):
        self._surface = object()
        super(LargeReactionPool, self).__init__(dim, x, y, z, block_entity_data)
        self._init_ios(refresh_on_sync=False)

    @accepts_slot_reads
    def get_recipe(self, slot_reads=None):
        idx, recipe = super(LargeReactionPool, self).get_recipe(slot_reads=slot_reads)
        recipe_id = recipe.recipe_id if recipe else ""
        if self.bdata[definition.K_RECIPE_ID] != recipe_id:
            self.bdata[definition.K_RECIPE_ID] = recipe_id
        return idx, recipe

    def _processor_on_ticking(self):
        if not self.StructureFinished():
            return
        recipe = self.current_recipe
        if recipe is None:
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_HEAT_LACK)
            return
        cold = bool(recipe.heat_cost and self.kelvin < recipe.min_temperature)
        self.UpdateDeactiveFlag(flags.DEACTIVE_FLAG_HEAT_LACK, cold)
        if not cold:
            if recipe.heat_cost:
                factor = min(
                    1.0,
                    (self.kelvin - recipe.min_temperature)
                    / float(recipe.fit_temperature - recipe.min_temperature),
                )
                # 二进制小数可在方块存档中精确保存，临界温度从最小一步起步。
                step = max(1, int(256 * factor)) / 256.0
            else:
                step = 1.0
            self._step = min(self.ticks_left, step)
            done = recipe.tick_duration - self.ticks_left
            self._charge = int(
                ceil((done + self._step) * recipe.power_cost)
                - ceil(done * recipe.power_cost)
            )
            self.UpdateDeactiveFlag(
                flags.DEACTIVE_FLAG_POWER_LACK, self.store_rf < self._charge
            )
        Processor._processor_on_ticking(self)

    def ProcessOnce(self):
        recipe = self.current_recipe
        self.ReducePower(self._charge, bypass_upgraders=True)
        if recipe.heat_cost:
            self.heat_value -= recipe.heat_cost * self._step / recipe.tick_duration
        self.ticks_left -= self._step
        return self.ticks_left <= 0

    def _refresh_io_bindings(self):
        super(LargeReactionPool, self)._refresh_io_bindings()
        # 有效结构之间直接替换窗或衬板时，接口实例可能完全相同。
        self._update_surface()

    def _on_structure_changed(self, ok):
        super(LargeReactionPool, self)._on_structure_changed(ok)
        self._update_surface()
        if ok:
            BUILD_LARGE_REACTION_POOL.finish(self.GetOwner())

    def transmit_materials(self):
        if self._io_busy or self._applying_recipe:
            return
        super(LargeReactionPool, self).transmit_materials()
        self._update_surface()

    def _channel_surface(self, port, slot):
        tanks = [self.fluids[slot]] + [machine.fluids[0] for machine in self._live_ports(port)]
        volumes = {}
        for tank in tanks:
            fid = tank.fluid_id
            if fid and fid not in Gas.all_sub() and fid != Acid.HYDROGEN_CHLORIDE:
                volumes[fid] = volumes.get(fid, 0.0) + tank.volume
        if not volumes:
            return None
        fid = min(volumes, key=lambda key: (-volumes[key], key))
        return fid, volumes[fid], sum(tank.max_volume for tank in tanks)

    def _update_surface(self):
        surface = None
        if self.StructureFinished() and self.GetFunctionalBlockPoses().get(Pool.WINDOW):
            liquid = self._channel_surface(*FLUID_OUTPUTS[0])
            if not liquid:
                for port, slot in FLUID_INPUTS:
                    candidate = self._channel_surface(port, slot)
                    if candidate and (not liquid or candidate[1] > liquid[1]):
                        liquid = candidate
            if liquid:
                x, y, z = min(self.area.rotated_palette.air_poses, key=lambda pos: pos[1])
                fid, volume, capacity = liquid
                surface = (fid, volume / float(capacity), x + 0.5, float(y), z + 0.5)
        if surface != self._surface:
            self._surface = surface
            self.bdata[definition.K_SURFACE] = (
                {"id": surface[0], "ratio": surface[1], "origin": list(surface[2:])} if surface else None
            )
