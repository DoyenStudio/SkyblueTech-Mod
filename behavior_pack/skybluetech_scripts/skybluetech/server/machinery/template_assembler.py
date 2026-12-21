# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

from skybluetech_scripts.tooldelta.define import Item
from skybluetech_scripts.tooldelta.utils import nbt

from .basic.item_container import ItemContainer
from ...common.define.id_enum import (
    INSCRIBING_TEMPLATE,
    Machinery,
)
from ...common.events.machinery.template_assembler import (
    TemplateAssemblerUpdateRecipeEvent,
    TemplateAssemblerUpdateRecipeEvent2,
)
from ...common.machinery_def.template_assembler import (
    K_TEMPLATE_ITEM_COUNT,
    K_TEMPLATE_ITEM_ID,
    K_TEMPLATE_ITEM_IS_TAG,
    K_TEMPLATE_ITEMS,
    STORE_RF_MAX,
    TEMPLATE_SLOT_INDEX,
    GetResultByTemplateGraph,
    TemplateAssemblerRecipe,
    TemplateAssemblerRecipesCollection,
)
from ...common.machinery_def.template_assembler import (
    recipes as Recipes,
)
from ...common.misc.inscribing_template import K_UD_TEMPLATE_GRAPH
from .basic import MultiFluidContainer, Processor, UpgradeControl
from .core import RegisterMachine


@RegisterMachine
class TemplateAssembler(Processor, MultiFluidContainer):
    block_name = Machinery.TEMPLATE_ASSEMBLER
    store_rf_max = STORE_RF_MAX
    dump_progress_to_block_entity_data = True
    process_item = True
    recipes = TemplateAssemblerRecipesCollection(register=False)  # type: TemplateAssemblerRecipesCollection
    item_input_slots = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
    item_output_slots = (11,)
    upgrade_slot_start = 12
    upgrade_slots = 4

    def __init__(self, dim, x, y, z, block_entity_data):
        super(TemplateAssembler, self).__init__(dim, x, y, z, block_entity_data)
        self.update_template_slot()
        self.sync_recipe()
        self.recheck_recipe()
        self.handler.SubscribeOnSlotUpdate(self._template_assembler_on_slot_update)


    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        results = (
            ItemContainer.IsValidInput(self, slot, item),
            UpgradeControl.IsValidInput(self, slot, item),
            self._template_assembler_is_valid_input(slot, item),
        )
        return all(results)

    def _template_assembler_is_valid_input(self, slot, item):
        # type: (int, Item) -> bool
        if slot == TEMPLATE_SLOT_INDEX:
            return item.id == INSCRIBING_TEMPLATE
        else:
            return Processor.IsValidInput(self, slot, item)

    def _template_assembler_on_slot_update(self, slot_pos):
        # type: (int) -> None
        if slot_pos != TEMPLATE_SLOT_INDEX:
            return
        self.update_template_slot()
        self.recheck_recipe()
        self.sync_recipe()
        # TODO: 重复发送两遍 BUG: 只发一遍可能丢包 fuck netease
        TemplateAssemblerUpdateRecipeEvent().sendMulti(self.ui_sync.GetPlayersInSync())
        TemplateAssemblerUpdateRecipeEvent2().sendMulti(self.ui_sync.GetPlayersInSync())

    def update_template_slot(self):
        item = self.GetSlotItem(TEMPLATE_SLOT_INDEX, get_user_data=True)
        if item is None or item.userData is None:
            self.recipes = TemplateAssemblerRecipesCollection(register=False)  # no recipe
            return
        graph = item.userData.get(K_UD_TEMPLATE_GRAPH, None)
        if graph is None:
            self.recipes = TemplateAssemblerRecipesCollection(register=False)  # no recipe
            return
        graph = [nbt.ValueOf(i) for i in graph]
        result_item_id = GetResultByTemplateGraph(graph, CF.CreateGame(LEVEL_ID).GetSeed())
        if result_item_id is None:
            self.recipes = TemplateAssemblerRecipesCollection(register=False)  # no recipe
        else:
            self.recipes = TemplateAssemblerRecipesCollection(
                Recipes.recipes_mapping[result_item_id],
                register=False,
            )

    def sync_recipe(self):
        sync_list = [{K_TEMPLATE_ITEM_ID: None}] * 9  # type: list[dict]
        if self.recipes.recipes_mapping:
            recipe = next(iter(self.recipes.recipes_mapping.values()))
            if not isinstance(recipe, TemplateAssemblerRecipe):
                return
            for i in range(9):
                item_input = recipe.input_items.get(i)
                if item_input is None:
                    continue
                sync_list[i] = {
                    K_TEMPLATE_ITEM_ID: item_input.id,
                    K_TEMPLATE_ITEM_IS_TAG: item_input.is_tag,
                    K_TEMPLATE_ITEM_COUNT: item_input.count,
                }
        self.bdata[K_TEMPLATE_ITEMS] = sync_list
