# coding=utf-8
from skybluetech_scripts.tooldelta.define import Item

from ...common.define import flags
from ...common.define.id_enum import Machinery
from ...common.machinery_def.hydroponic_bed import (
    K_CROP_BLOCK_ID,
    K_GROW_STAGE,
    K_STAGE_GROW_TICKS,
    K_WATER_STORE,
    MAX_WATER_STORE,
    ONCE_WATER_COST,
    POWER_COST,
    STORE_RF_MAX,
    WORK_TICK_DELAY,
    HydroponicBedRecipe,
)
from ...common.machinery_def.hydroponic_bed import (
    recipes as Recipes,
)
from .basic import (
    GUIControl,
    ItemContainer,
    PowerControl,
    WorkRenderer,
)
from .core import RegisterMachine
from .core.pool import GetLoadedMachine


@RegisterMachine
class HydroponicBed(WorkRenderer, PowerControl, GUIControl, ItemContainer):
    block_name = Machinery.HYDROPONIC_BED
    use_global_tick = True
    item_input_slots = (0,)
    running_power = POWER_COST
    store_rf_max = STORE_RF_MAX

    def __init__(self, dim, x, y, z, block_entity_data):
        super(HydroponicBed, self).__init__(dim, x, y, z, block_entity_data)
        seed_item = self.GetSlotItem(0)
        self.crop_id = (
            seed_item.id
            if seed_item and seed_item.id in Recipes.recipes_mapping
            else None
        )
        self.set_crop_block_id(
            Recipes.recipes_mapping[self.crop_id].crop_block_id
            if self.crop_id is not None
            else None
        )
        self.ticks = 0
        self.handler.SubscribeOnSlowTicking(self._hydroponic_bed_on_ticking)
        self.handler.SubscribeOnSlotUpdate(self._hydroponic_bed_on_slot_update)


    def _hydroponic_bed_on_ticking(self, elapsed_ticks):
        if self.IsActive():
            self.ticks += elapsed_ticks
        if self.ticks >= WORK_TICK_DELAY:
            self.ticks -= WORK_TICK_DELAY
            if self.PowerEnough() and self.take_water():
                self.ReducePower()
                self.work_once()
        self.handler.LimitSlowTickDelay(WORK_TICK_DELAY - self.ticks)

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        results = (
            ItemContainer.IsValidInput(self, slot, item),
            self._hydroponic_bed_is_valid_input(slot, item),
        )
        return all(results)

    def _hydroponic_bed_is_valid_input(self, slot, item):
        # type: (int, Item) -> bool
        return item.id in Recipes.recipes_mapping

    def _hydroponic_bed_on_slot_update(self, slot_pos):
        # type: (int) -> None
        seed_item = self.GetSlotItem(0)
        self.crop_id = (
            seed_item.id
            if seed_item and seed_item.id in Recipes.recipes_mapping
            else None
        )
        self.set_crop_block_id(
            Recipes.recipes_mapping[self.crop_id].crop_block_id
            if self.crop_id is not None
            else None
        )
        if self.crop_id is None:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_NO_RECIPE)
        else:
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_NO_RECIPE)


    def work_once(self):
        if self.crop_id is not None:
            self.stage_grow_ticks += WORK_TICK_DELAY
            if (
                self.stage_grow_ticks
                >= Recipes.recipes_mapping[self.crop_id].grow_stage_ticks
            ):
                self.grow_stage += 1
                self.stage_grow_ticks = 0
                if self.grow_stage + 1 >= Recipes.recipes_mapping[self.crop_id].stages:
                    self.finish_once(Recipes.recipes_mapping[self.crop_id])
                    self.grow_stage = 0

    def take_water(self):
        if self.water_store < MAX_WATER_STORE / 2:
            from .hydroponic_base import HydroponicBase

            m = GetLoadedMachine(self.dim, self.x, self.y - 1, self.z)
            if isinstance(m, HydroponicBase):
                vol = m.GetWaterVolume()
                req_water = min(vol, MAX_WATER_STORE - self.water_store)
                if req_water > 0:
                    self.water_store += req_water
                    m.TakeWater(req_water)
        if self.water_store >= ONCE_WATER_COST:
            self.water_store -= ONCE_WATER_COST
            return True
        else:
            return False

    def finish_once(self, recipe):
        # type: (HydroponicBedRecipe) -> None
        from .hydroponic_base import HydroponicBase

        out_seed_count = recipe.rand_seed_count() - 1
        m = GetLoadedMachine(self.dim, self.x, self.y - 1, self.z)
        if isinstance(m, HydroponicBase):
            m.OutputItem(Item(recipe.seed_item, count=out_seed_count))
            for out_crop in recipe.rand_harvest_output():
                m.OutputItem(Item(out_crop.id))

    def set_crop_block_id(self, value):
        # type: (str | None) -> None
        self.bdata[K_CROP_BLOCK_ID] = value

    @property
    def grow_stage(self):
        # type: () -> int
        return self.bdata[K_GROW_STAGE] or 0

    @grow_stage.setter
    def grow_stage(self, value):
        # type: (int) -> None
        self.bdata[K_GROW_STAGE] = value

    @property
    def stage_grow_ticks(self):
        # type: () -> int
        return self.bdata[K_STAGE_GROW_TICKS] or 0

    @stage_grow_ticks.setter
    def stage_grow_ticks(self, value):
        # type: (int) -> None
        self.bdata[K_STAGE_GROW_TICKS] = value

    @property
    def water_store(self):
        # type: () -> float
        return self.bdata[K_WATER_STORE] or 0.0

    @water_store.setter
    def water_store(self, value):
        # type: (float) -> None
        self.bdata[K_WATER_STORE] = value
