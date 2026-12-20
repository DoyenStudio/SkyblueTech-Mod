# coding=utf-8
#
from ..define.id_enum import Machinery, Ingots, DEACTIVATION_REDSTONE, REDSTONEFLUX_CORE
from ..define.tag_enum.items import DustTag, IngotTag
from ..mini_jei.core import RecipesCollection
from ..mini_jei.machinery.alloy_furnace import (
    AlloyFurnaceRecipe,
    MachineRecipe,
    Input,
    Output,
    gen_preset_recipe,
)

RF_MAX = 8800

DEFAULT_TICK_DURATION = 160
DEFAULT_POWER = 80
L_TICK_DURATION = 240
L_POWER = 120
dust_rcp = gen_preset_recipe(DEFAULT_POWER, DEFAULT_TICK_DURATION)
ingot_rcp = gen_preset_recipe(L_POWER, L_TICK_DURATION)


# AlloyFurnaceRecipe 将全部材料归入无序输入组 (0, 1, 2, 3)，
# 输入键仅决定展示顺序；产物保持有序，固定使用输出槽 4。
recipes = RecipesCollection(
    Machinery.ALLOY_FURNACE,
    # Alloy
    # alumite
    ingot_rcp(
        {
            0: Input(IngotTag.ALUMINUM, 3, is_tag=True),
            1: Input(IngotTag.TITANIUM, 2, is_tag=True),
            2: Input("minecraft:iron_ingot", 1),
        },
        {4: Output(Ingots.ALUMITE, 3)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.ALUMINUM, 3, is_tag=True),
            1: Input(DustTag.TITANIUM, 2, is_tag=True),
            2: Input(DustTag.IRON, is_tag=True),
        },
        {4: Output(Ingots.ALUMITE, 3)},
    ),
    # bronze
    dust_rcp(
        {0: Input(DustTag.COPPER, 3, is_tag=True), 1: Input(DustTag.TIN, 1, is_tag=True)},
        {4: Output(Ingots.BRONZE, 4)},
    ),
    ingot_rcp(
        {0: Input("minecraft:copper_ingot", 3), 1: Input(IngotTag.TIN, 1, is_tag=True)},
        {4: Output(Ingots.BRONZE, 4)},
    ),
    # cupronickel
    dust_rcp(
        {
            0: Input(DustTag.COPPER, is_tag=True),
            1: Input(DustTag.NICKEL, is_tag=True),
        },
        {4: Output(Ingots.CUPRONICKEL, 1)},
    ),
    ingot_rcp(
        {
            0: Input("minecraft:copper_ingot"),
            1: Input(IngotTag.NICKEL, is_tag=True),
        },
        {4: Output(Ingots.CUPRONICKEL, 1)},
    ),
    # invar
    dust_rcp(
        {0: Input(DustTag.IRON, 2, is_tag=True), 1: Input(DustTag.NICKEL, 1, is_tag=True)},
        {4: Output(Ingots.INVAR, 3)},
    ),
    ingot_rcp(
        {0: Input("minecraft:iron_ingot", 2), 1: Input(IngotTag.NICKEL, 1, is_tag=True)},
        {4: Output(Ingots.INVAR, 3)},
    ),
    # light skyblue
    ingot_rcp(
        {
            0: Input(IngotTag.TIN, 2, is_tag=True),
            2: Input(DustTag.LAPIS, is_tag=True),
        },
        {4: Output(Ingots.LIGHT_SKYBLUE, 2)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.TIN, 2, is_tag=True),
            2: Input(DustTag.LAPIS, is_tag=True),
        },
        {4: Output(Ingots.LIGHT_SKYBLUE, 2)},
    ),
    # steel
    dust_rcp(
        {0: Input(DustTag.IRON, 1, is_tag=True), 2: Input(DustTag.CARBON, 1, is_tag=True)},
        {4: Output(Ingots.STEEL, 1)},
    ),
    ingot_rcp(
        {0: Input("minecraft:iron_ingot", 1), 2: Input(DustTag.CARBON, 1, is_tag=True)},
        {4: Output(Ingots.STEEL, 1)},
    ),
    # netherite
    dust_rcp(
        {
            0: Input("minecraft:gold_ingot", 2),
            2: Input(DustTag.ANCIENT_DEBRIS, 3, is_tag=True),
        },
        {4: Output("minecraft:netherite_ingot", 1)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.GOLD, 2, is_tag=True),
            2: Input(DustTag.ANCIENT_DEBRIS, 3, is_tag=True),
        },
        {4: Output("minecraft:netherite_ingot", 1)},
    ),
    # soldering
    ingot_rcp(
        {
            0: Input(IngotTag.TIN, 2, is_tag=True),
            2: Input(IngotTag.LEAD, is_tag=True),
        },
        {4: Output(Ingots.SOLDERING, 3)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.TIN, 2, is_tag=True),
            2: Input(DustTag.LEAD, is_tag=True),
        },
        {4: Output(Ingots.SOLDERING, 3)},
    ),
    # superconduct
    ingot_rcp(
        {
            0: Input(IngotTag.SILVER, is_tag=True),
            1: Input(IngotTag.PLATINUM, is_tag=True),
            2: Input("minecraft:lapis_lazuli"),
            3: Input(DEACTIVATION_REDSTONE),
        },
        {4: Output(Ingots.SUPERCONDUCT, 2)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.SILVER, is_tag=True),
            1: Input(DustTag.PLATINUM, is_tag=True),
            2: Input(DustTag.LAPIS, is_tag=True),
            3: Input(DEACTIVATION_REDSTONE),
        },
        {4: Output(Ingots.SUPERCONDUCT, 2)},
    ),
    # ultraheatinum
    ingot_rcp(
        {
            0: Input(IngotTag.CUPRONICKEL, is_tag=True),
            1: Input(IngotTag.INVAR, is_tag=True),
            2: Input("minecraft:netherbrick"),
            3: Input("minecraft:blaze_powder"),
        },
        {4: Output(Ingots.ULTRAHEATINUM, 1)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.CUPRONICKEL, is_tag=True),
            1: Input(DustTag.INVAR, is_tag=True),
            2: Input("minecraft:netherbrick"),
            3: Input("minecraft:blaze_powder"),
        },
        {4: Output(Ingots.ULTRAHEATINUM, 1)},
    ),
    # enhanced alloy
    ingot_rcp(
        {
            0: Input(IngotTag.INVAR, is_tag=True),
            1: Input(IngotTag.TITANIUM, is_tag=True),
            2: Input(DustTag.ANCIENT_DEBRIS, is_tag=True),
            3: Input(DustTag.OBSIDIAN, is_tag=True),
        },
        {4: Output(Ingots.ENHANCED_ALLOY, 1)},
    ),
    dust_rcp(
        {
            0: Input(DustTag.INVAR, is_tag=True),
            1: Input(DustTag.TITANIUM, is_tag=True),
            2: Input(DustTag.ANCIENT_DEBRIS, is_tag=True),
            3: Input(DustTag.OBSIDIAN, is_tag=True),
        },
        {4: Output(Ingots.ENHANCED_ALLOY, 1)},
    ),
    AlloyFurnaceRecipe(
        {0: Input("minecraft:redstone"), 2: Input(DEACTIVATION_REDSTONE)},
        {4: Output(REDSTONEFLUX_CORE, 2)},
        power_cost=40,
        tick_duration=160,
    ),
    AlloyFurnaceRecipe(
        {0: Input("minecraft:iron_ingot")},
        {4: Output(Ingots.REFINED_IRON, 1)},
        power_cost=50,
        tick_duration=160,
    ),
)  # type: RecipesCollection[MachineRecipe]
