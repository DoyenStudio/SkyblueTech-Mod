# codng=utf-8
from skybluetech_scripts.tooldelta.define import Item

from ..define import id_enum, tag_enum
from .chunk_anchor import ANCHOR as CHUNK_ANCHOR
from ..define.tag_enum import Pincer, Wrench
from ..mini_jei.core import RecipesCollection
from ..mini_jei.machinery.machinery_workstation import (
    Input,
)
from ..mini_jei.machinery.machinery_workstation import (
    MachineryWorkstationRecipe as MRecipe,
)

K_CRAFTING_PROGRESS = "st:crafting_progress"
K_OUTPUT_ITEM_ID = "st:output_item_id"
K_NEED_TOOL = "st:need_tool"

# SORTED BY OUTPUT ITEM ID
recipes = RecipesCollection(
    id_enum.Machinery.MACHINERY_WORKSTATION,
    # air compressor
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            1: Input(id_enum.FluidPipe.BRONZE),
            2: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            3: Input("minecraft:iron_bars"),
            4: Input(id_enum.AIR_COMPRESS_UNIT),
            5: Input("minecraft:iron_bars"),
            6: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            7: Input(id_enum.FluidPipe.BRONZE),
            8: Input(tag_enum.PlateTag.INVAR, is_tag=True),
        },
        id_enum.Machinery.AIR_COMPRESSOR,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # air vent
    MRecipe(
        {
            1: Input(tag_enum.PlateTag.IRON, is_tag=True),
            4: Input(tag_enum.StickTag.STEEL, is_tag=True),
            7: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.AIR_VENT,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        1,
    ),
    # alloy furnace
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            1: Input("minecraft:blast_furnace"),
            2: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            3: Input("minecraft:nether_brick"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:nether_brick"),
            6: Input("minecraft:redstone"),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input("minecraft:redstone"),
        },
        id_enum.Machinery.ALLOY_FURNACE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # assembler
    MRecipe(
        {
            0: Input("minecraft:lapis_lazuli"),
            1: Input("minecraft:paper"),
            2: Input("minecraft:lapis_lazuli"),
            3: Input(id_enum.Wrench.INVAR),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.Pincer.INVAR),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.ASSEMBLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # battery matrix structure
    MRecipe(
        {
            1: Input(id_enum.REDSTONEFLUX_CORE),
            3: Input(id_enum.Wire.SILVER_INSULATED),
            4: Input(id_enum.BatteryMatrix.FRAME),
            5: Input(id_enum.Wire.SILVER_INSULATED),
            7: Input(id_enum.ControlCircuit.ADVANCED),
        },
        id_enum.BatteryMatrix.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        32,
    ),
    MRecipe(
        {
            0: Input(id_enum.Ingots.LIGHT_SKYBLUE),
            1: Input(tag_enum.PlateTag.TIN, is_tag=True),
            2: Input(id_enum.Ingots.LIGHT_SKYBLUE),
            3: Input(id_enum.Wire.SILVER_INSULATED),
            4: Input(id_enum.REDSTONEFLUX_CORE),
            5: Input(id_enum.Wire.SILVER_INSULATED),
            6: Input(id_enum.Ingots.LIGHT_SKYBLUE),
            7: Input(tag_enum.PlateTag.TIN, is_tag=True),
            8: Input(id_enum.Ingots.LIGHT_SKYBLUE),
        },
        id_enum.BatteryMatrix.CORE,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # bedrock lava drill structure
    MRecipe(
        {
            0: Input(id_enum.ELECTRIC_MOTOR),
            1: Input(id_enum.ELECTRIC_MOTOR),
            2: Input(id_enum.ELECTRIC_MOTOR),
            3: Input(id_enum.Wire.SILVER_INSULATED),
            4: Input(id_enum.BedrockLavaDrill.FRAME),
            5: Input(id_enum.Wire.SILVER_INSULATED),
            7: Input(id_enum.ControlCircuit.ADVANCED),
        },
        id_enum.BedrockLavaDrill.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        32,
    ),
    # brine evaporation pond controller
    MRecipe(
        {
            0: Input("minecraft:brick_block"),
            1: Input("minecraft:lever"),
            2: Input("minecraft:brick_block"),
            3: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            4: Input("minecraft:iron_trapdoor"),
            5: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            6: Input("minecraft:brick_block"),
            7: Input("minecraft:blast_furnace"),
            8: Input("minecraft:brick_block"),
        },
        id_enum.BrineEvaporationPond.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # charger
    MRecipe(
        {
            0: Input(tag_enum.StickTag.TIN, is_tag=True),
            1: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.Wire.COPPER),
            4: Input(id_enum.REDSTONEFLUX_CORE),
            6: Input(tag_enum.StickTag.TIN, is_tag=True),
            7: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.CHARGER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # chunk anchor
    MRecipe(
        {
            0: Input("minecraft:glass"),
            1: Input("minecraft:glass"),
            2: Input("minecraft:glass"),
            3: Input("minecraft:glass"),
            4: Input(id_enum.SKYBLUE_CORE),
            5: Input("minecraft:glass"),
            6: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            7: Input("minecraft:nether_star"),
            8: Input(tag_enum.PlateTag.INVAR, is_tag=True),
        },
        CHUNK_ANCHOR,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # compressor
    MRecipe(
        {
            1: Input("minecraft:piston"),
            3: Input(tag_enum.PlateTag.IRON, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.IRON, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.COMPRESSOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # deepslate lava vibrator
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            1: Input(tag_enum.StickTag.INVAR, is_tag=True),
            2: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            3: Input("minecraft:iron_bars"),
            4: Input("minecraft:heavy_core"),
            5: Input("minecraft:iron_bars"),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input(id_enum.REDSTONEFLUX_CORE),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.DEEPSLATE_LAVA_VIBRATOR,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        24,
    ),
    # digger
    MRecipe(
        {
            1: Input(id_enum.DRILL_TOP_STEEL),
            3: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            4: Input(id_enum.ELECTRIC_MOTOR),
            5: Input(id_enum.Plates.STEEL),
            6: Input(id_enum.Wire.COPPER),
            7: Input(id_enum.ItemPipe.STEEL),
            8: Input(id_enum.Wire.COPPER),
        },
        id_enum.Machinery.DIGGER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        12,
    ),
    # distillation chamber
    MRecipe(
        {
            1: Input("minecraft:glass"),
            4: Input(id_enum.MACHINERY_FRAME),
            7: Input(tag_enum.PlateTag.COPPER, is_tag=True),
        },
        id_enum.Machinery.DISTILLATION_CHAMBER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # distillation column
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            1: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            2: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            3: Input(id_enum.HEAT_EXCHANGER),
            4: Input(id_enum.DistillationColumn.FRAME, 1),
            5: Input(id_enum.HEAT_EXCHANGER),
            6: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            7: Input("minecraft:glass_pane"),
            8: Input(tag_enum.PlateTag.COPPER, is_tag=True),
        },
        id_enum.DistillationColumn.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        24,
    ),
    # effluent outfall
    MRecipe(
        {
            0: Input(id_enum.Plates.HDPE),
            1: Input(id_enum.Plates.HDPE),
            2: Input(id_enum.Plates.HDPE),
            3: Input(tag_enum.StickTag.TIN, is_tag=True),
            5: Input(tag_enum.StickTag.TIN, is_tag=True),
            6: Input(id_enum.Plates.HDPE),
            7: Input(id_enum.Plates.HDPE),
            8: Input(id_enum.Plates.HDPE),
        },
        id_enum.Machinery.EFFLUENT_OUTFALL,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        4,
    ),
    # electric crafter
    MRecipe(
        {
            1: Input("minecraft:crafting_table"),
            3: Input("minecraft:piston"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:piston"),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.ELECTRIC_CRAFTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # electric heater
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.IRON, is_tag=True),
            1: Input(id_enum.HEAT_PLATE),
            2: Input(tag_enum.PlateTag.IRON, is_tag=True),
            3: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.ELECTRIC_HEATER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # electric machinery workstation
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            1: Input(id_enum.ControlCircuit.ADVANCED),
            2: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            3: Input(id_enum.Wrench.SKYBLUE),
            4: Input(id_enum.Machinery.MACHINERY_WORKSTATION),
            5: Input(id_enum.Pincer.SKYBLUE),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input(id_enum.MACHINERY_FRAME),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.ELECTRIC_MACHINERY_WORKSTATION,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # electrolyzer
    MRecipe(
        {
            0: Input(tag_enum.StickTag.COPPER, is_tag=True),
            1: Input(id_enum.ELECTROLYTIC_PANE),
            2: Input(tag_enum.StickTag.COPPER, is_tag=True),
            3: Input(id_enum.Tank.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.Tank.STEEL),
            6: Input(id_enum.REDSTONEFLUX_CORE),
            7: Input(tag_enum.PlateTag.TIN, is_tag=True),
            8: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.ELECTROLYZER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # energy cube : junior
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            1: Input(id_enum.Batteries.JUNIOR),
            2: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            3: Input(id_enum.Batteries.JUNIOR),
            4: Input(id_enum.SKYBLUE_CORE),
            5: Input(id_enum.Batteries.JUNIOR),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.Batteries.JUNIOR),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.ENERGY_CUBE_JUNIOR,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # engraver
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.TIN, is_tag=True),
            1: Input(id_enum.LASER_PROBE),
            2: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.LASER_PROBE),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.LASER_PROBE),
            6: Input(id_enum.Coils.COPPER),
            7: Input(id_enum.REDSTONEFLUX_CORE),
            8: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.ENGRAVER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # farming station
    MRecipe(
        {
            3: Input("minecraft:iron_hoe"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:iron_hoe"),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.FARMING_STATION,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # flotation machine
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            1: Input(id_enum.ELECTRIC_MOTOR),
            2: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            3: Input(id_enum.Tank.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.FluidPipe.CHEMICAL),
            6: Input(id_enum.AIR_COMPRESS_UNIT),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(id_enum.Tank.STEEL),
        },
        id_enum.Machinery.FLOTATION_MACHINE,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # fluid avg splitter
    MRecipe(
        {
            0: Input(tag_enum.StickTag.INVAR, is_tag=True),
            1: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            2: Input(tag_enum.StickTag.INVAR, is_tag=True),
            3: Input(id_enum.FluidPipe.BRONZE),
            4: Input(id_enum.Tank.INVAR),
            5: Input(id_enum.FluidPipe.BRONZE),
            6: Input(tag_enum.StickTag.INVAR, is_tag=True),
            7: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            8: Input(tag_enum.StickTag.INVAR, is_tag=True),
        },
        id_enum.Machinery.FLUID_AVG_SPLITTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # fluid condenser
    MRecipe(
        {
            1: Input(id_enum.HEAT_EXCHANGER),
            3: Input("minecraft:blue_ice"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:blue_ice"),
            6: Input(id_enum.FluidPipe.BRONZE),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input(id_enum.ItemPipe.STEEL),
        },
        id_enum.Machinery.FLUID_CONDENSER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # fluid splitter
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.TIN, is_tag=True),
            1: Input("minecraft:cauldron"),
            2: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.FluidPipe.CUPRONICKEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.FluidPipe.CUPRONICKEL),
            6: Input("minecraft:iron_ingot"),
            7: Input(id_enum.Tank.STEEL),
            8: Input("minecraft:iron_ingot"),
        },
        id_enum.Machinery.FLUID_SPLITTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # forester
    MRecipe(
        {
            1: Input(tag_enum.StickTag.IRON, is_tag=True),
            3: Input("minecraft:iron_axe"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:iron_axe"),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.FORESTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # freezer
    MRecipe(
        {
            1: Input(id_enum.AIR_COMPRESS_UNIT),
            3: Input("minecraft:blue_ice"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:blue_ice"),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.FREEZER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # fuel heater
    MRecipe(
        {
            1: Input("minecraft:furnace"),
            3: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            4: Input(id_enum.REDSTONEFLUX_CORE),
            5: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input("minecraft:copper_ingot"),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.FUEL_HEATER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # gas burning generator
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            1: Input(id_enum.REDSTONEFLUX_CORE),
            2: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            3: Input(id_enum.Wire.COPPER),
            4: Input(id_enum.HEAT_EXCHANGER),
            5: Input(id_enum.Wire.COPPER),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(tag_enum.PlateTag.TIN, is_tag=True),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.GAS_BURNING_GENERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # gas metal lurgical furnace
    MRecipe(
        {
            0: Input(id_enum.FluidPipe.CHEMICAL),
            1: Input(id_enum.Tank.STEEL),
            2: Input(id_enum.FluidPipe.CHEMICAL),
            3: Input(id_enum.GasMetallurgicalFurnace.FRAME),
            4: Input(id_enum.Machinery.ELECTRIC_HEATER),
            5: Input(id_enum.GasMetallurgicalFurnace.FRAME),
            6: Input(tag_enum.IngotTag.CUPRONICKEL, is_tag=True),
            7: Input(id_enum.ControlCircuit.PROFESSIONAL),
            8: Input(tag_enum.IngotTag.CUPRONICKEL, is_tag=True),
        },
        id_enum.GasMetallurgicalFurnace.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # geo thermal generator
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            1: Input(id_enum.REDSTONEFLUX_CORE),
            2: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            3: Input(id_enum.Wire.COPPER_INSULATED),
            4: Input(id_enum.HEAT_EXCHANGER),
            5: Input(id_enum.Wire.COPPER_INSULATED),
            6: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            7: Input("minecraft:hopper"),
            8: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
        },
        id_enum.Machinery.GEO_THERMAL_GENERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # heat melting chamber
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.SKYBLUE, is_tag=True),
            1: Input(tag_enum.PlateTag.SKYBLUE, is_tag=True),
            2: Input(tag_enum.PlateTag.SKYBLUE, is_tag=True),
            3: Input("minecraft:glass_pane"),
            4: Input("minecraft:iron_trapdoor"),
            5: Input("minecraft:glass_pane"),
            6: Input(tag_enum.PlateTag.SKYBLUE, is_tag=True),
            7: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            8: Input(tag_enum.PlateTag.SKYBLUE, is_tag=True),
        },
        id_enum.Machinery.HEAT_MELTING_CHAMBER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # high temp electrolyzer
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.ULTRAHEATINUM, is_tag=True),
            1: Input(id_enum.ELECTROLYTIC_PANE),
            2: Input(tag_enum.PlateTag.ULTRAHEATINUM, is_tag=True),
            3: Input(id_enum.FluidPipe.CHEMICAL),
            4: Input(id_enum.Machinery.ELECTROLYZER),
            5: Input(id_enum.Tank.STEEL),
            6: Input(id_enum.REDSTONEFLUX_CORE),
            7: Input(id_enum.HEAT_EXCHANGER),
            8: Input(id_enum.ControlCircuit.ADVANCED),
        },
        id_enum.Machinery.HIGH_TEMP_ELECTROLYZER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # hover text displayer
    MRecipe(
        {
            1: Input("minecraft:glowstone_dust"),
            3: Input(tag_enum.StickTag.TIN, is_tag=True),
            4: Input(id_enum.SKYBLUE_CORE),
            5: Input(tag_enum.StickTag.TIN, is_tag=True),
            6: Input(id_enum.Plates.TIN),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(id_enum.Plates.TIN),
        },
        id_enum.Machinery.HOVER_TEXT_DISPLAYER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        16,
    ),
    # hydroponic base
    MRecipe(
        {
            1: Input("minecraft:hopper"),
            3: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            4: Input("minecraft:chest"),
            5: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.HYDROPONIC_BASE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # hydroponic bed
    MRecipe(
        {
            0: Input("minecraft:glass_pane"),
            1: Input("minecraft:lantern"),
            2: Input("minecraft:glass_pane"),
            3: Input("minecraft:glass_pane"),
            5: Input("minecraft:glass_pane"),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input("minecraft:mud"),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.HYDROPONIC_BED,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # hydroponic bed sand
    MRecipe(
        {
            0: Input("minecraft:glass_pane"),
            1: Input("minecraft:lantern"),
            2: Input("minecraft:glass_pane"),
            3: Input("minecraft:glass_pane"),
            5: Input("minecraft:glass_pane"),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input(id_enum.DUST_BLOCK),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.HYDROPONIC_BED_SAND,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # industrial centrifuge
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            1: Input(id_enum.ELECTRIC_MOTOR),
            2: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            3: Input(id_enum.Tank.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.Tank.STEEL),
            6: Input(id_enum.FluidPipe.CHEMICAL),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(id_enum.FluidPipe.CHEMICAL),
        },
        id_enum.Machinery.INDUSTRIAL_CENTRIFUGE,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # industrial_fan
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            1: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            2: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            3: Input(id_enum.ELECTRIC_MOTOR),
            4: Input(id_enum.FAN_BLADE),
            5: Input(tag_enum.StickTag.STEEL, is_tag=True),
            6: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            7: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            8: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
        },
        id_enum.Machinery.INDUSTRIAL_FAN,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # infrared heat generator
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            1: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            2: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            3: Input(id_enum.Coils.LARGE_COPPER),
            4: Input(id_enum.Machinery.ELECTRIC_HEATER),
            5: Input(id_enum.Coils.LARGE_COPPER),
            6: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
        },
        id_enum.Machinery.INFRARED_HEAT_GENERATOR,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # item splitter
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.TIN, is_tag=True),
            1: Input("minecraft:hopper"),
            2: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.ItemPipe.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.ItemPipe.STEEL),
            6: Input("minecraft:iron_ingot"),
            7: Input("minecraft:chest"),
            8: Input("minecraft:iron_ingot"),
        },
        id_enum.Machinery.ITEM_SPLITTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # item spreader
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.TIN, is_tag=True),
            1: Input("minecraft:hopper"),
            2: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.ItemPipe.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.ItemPipe.STEEL),
            6: Input("minecraft:iron_ingot"),
            7: Input("minecraft:piston"),
            8: Input("minecraft:iron_ingot"),
        },
        id_enum.Machinery.ITEM_SPREADER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # large reaction pool controller
    MRecipe(
        {
            0: Input(id_enum.FluidPipe.CHEMICAL),
            1: Input(id_enum.Tank.STEEL),
            2: Input(id_enum.FluidPipe.CHEMICAL),
            3: Input(id_enum.LargeReactionPool.FRAME),
            4: Input(id_enum.Machinery.SMALL_CHEMICAL_REACTOR),
            5: Input(id_enum.LargeReactionPool.FRAME),
            6: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            7: Input(id_enum.ControlCircuit.PROFESSIONAL),
            8: Input(tag_enum.PlateTag.INVAR, is_tag=True),
        },
        id_enum.LargeReactionPool.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # lexical transmuter
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.TIN, is_tag=True),
            1: Input("minecraft:enchanting_table"),
            2: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.ItemPipe.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.ItemPipe.STEEL),
            6: Input("minecraft:redstone_block"),
            7: Input(id_enum.SKYBLUE_CORE),
            8: Input("minecraft:lapis_block"),
        },
        id_enum.Machinery.LEXICAL_TRANSMUTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # macerator
    MRecipe(
        {
            1: Input(id_enum.ELECTRIC_MOTOR),
            3: Input("minecraft:flint"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:flint"),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.MACERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # magma centrifuge
    MRecipe(
        {
            1: Input(id_enum.ELECTRIC_MOTOR),
            3: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            6: Input("minecraft:iron_ingot"),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input("minecraft:iron_ingot"),
        },
        id_enum.Machinery.MAGMA_CENTRIFUGE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # magma furnace
    MRecipe(
        {
            0: Input("minecraft:blaze_powder"),
            1: Input(id_enum.HEAT_PLATE),
            2: Input("minecraft:blaze_powder"),
            3: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.CUPRONICKEL, is_tag=True),
            6: Input("minecraft:nether_brick"),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input("minecraft:nether_brick"),
        },
        id_enum.Machinery.MAGMA_FURNACE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # metal press
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            1: Input("minecraft:piston"),
            2: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            3: Input("minecraft:heavy_weighted_pressure_plate"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:heavy_weighted_pressure_plate"),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.METAL_PRESS,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # miner
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.ENHANCED_ALLOY, is_tag=True),
            1: Input(id_enum.ControlCircuit.ADVANCED),
            2: Input(tag_enum.PlateTag.ENHANCED_ALLOY, is_tag=True),
            3: Input(tag_enum.StickTag.IRON, is_tag=True),
            4: Input(id_enum.Machinery.MINI_MINER),
            5: Input(tag_enum.StickTag.IRON, is_tag=True),
            6: Input(id_enum.MACHINERY_BASE_LIGHT),
            7: Input(id_enum.DRILL_TOP_HARDENED),
            8: Input(id_enum.MACHINERY_BASE_LIGHT),
        },
        id_enum.Machinery.MINER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # mini miner
    MRecipe(
        {
            1: Input(id_enum.ELECTRIC_MOTOR),
            3: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            6: Input(tag_enum.StickTag.INVAR, is_tag=True),
            7: Input(id_enum.DRILL_TOP_STEEL),
            8: Input(tag_enum.StickTag.INVAR, is_tag=True),
        },
        id_enum.Machinery.MINI_MINER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # mixed macerator
    MRecipe(
        {
            0: Input(id_enum.Coils.COPPER),
            1: Input(id_enum.ELECTRIC_MOTOR),
            2: Input(id_enum.Coils.COPPER),
            3: Input("minecraft:flint"),
            4: Input(id_enum.Machinery.MACERATOR),
            5: Input("minecraft:flint"),
            6: Input(id_enum.Sticks.STEEL),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(id_enum.Sticks.STEEL),
        },
        id_enum.Machinery.MIXED_MACERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # mixer
    MRecipe(
        {
            1: Input(id_enum.ELECTRIC_MOTOR),
            3: Input(tag_enum.StickTag.TIN, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.StickTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.MIXER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # oil extractor
    MRecipe(
        {
            1: Input("minecraft:piston"),
            3: Input(tag_enum.PlateTag.TIN, is_tag=True),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.OIL_EXTRACTOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # oilfuel generator
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            1: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            2: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            3: Input(tag_enum.StickTag.STEEL, is_tag=True),
            4: Input(id_enum.Coils.LARGE_COPPER),
            5: Input(id_enum.REDSTONEFLUX_CORE),
            6: Input("minecraft:smooth_stone_slab"),
            7: Input(tag_enum.PlateTag.IRON, is_tag=True),
            8: Input("minecraft:smooth_stone_slab"),
        },
        id_enum.Machinery.OILFUEL_GENERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        1,
    ),
    # precision cutter
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.TIN, is_tag=True),
            1: Input(id_enum.REDSTONEFLUX_CORE),
            2: Input(tag_enum.PlateTag.TIN, is_tag=True),
            3: Input(id_enum.ELECTRIC_MOTOR),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.ELECTRIC_MOTOR),
            6: Input(id_enum.Coils.COPPER),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input(id_enum.Coils.COPPER),
        },
        id_enum.Machinery.PRECISION_CUTTER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        16,
    ),
    # pump
    MRecipe(
        {
            1: Input(id_enum.ELECTRIC_MOTOR),
            3: Input(tag_enum.PlateTag.TIN, is_tag=True),
            4: Input(id_enum.Tank.STEEL),
            5: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
        },
        id_enum.Machinery.PUMP,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # reacting thermal generator
    MRecipe(
        {
            0: Input(id_enum.Ingots.LIGHT_SKYBLUE),
            1: Input(id_enum.REDSTONEFLUX_CORE),
            2: Input(id_enum.Ingots.LIGHT_SKYBLUE),
            3: Input(id_enum.Tank.BRONZE),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.Tank.STEEL),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input("minecraft:cauldron"),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.REACTING_THERMAL_GENERATOR,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        12,
    ),
    # redstone furnace
    MRecipe(
        {
            1: Input("minecraft:furnace"),
            3: Input(id_enum.HEAT_PLATE),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.BASIC),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.REDSTONE_FURNACE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # redstone generator
    MRecipe(
        {
            1: Input(id_enum.REDSTONEFLUX_CORE),
            3: Input("minecraft:copper_ingot"),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input("minecraft:copper_ingot"),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input("minecraft:repeater"),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.REDSTONE_GENERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # redstoneflux brake
    MRecipe(
        {
            0: Input("minecraft:redstone"),
            1: Input("minecraft:quartz"),
            2: Input("minecraft:redstone"),
            3: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            4: Input(id_enum.REDSTONEFLUX_CORE),
            5: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            6: Input(id_enum.Wire.TIN_INSULATED),
            7: Input("minecraft:target"),
            8: Input(id_enum.Wire.TIN_INSULATED),
        },
        id_enum.Machinery.REDSTONEFLUX_BRAKE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # rf repeater plant
    MRecipe(
        {
            1: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            3: Input(tag_enum.PlateTag.TIN, is_tag=True),
            4: Input(tag_enum.StickTag.SUPERCONDUCT, is_tag=True),
            5: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.MACHINERY_BASE_LIGHT),
        },
        id_enum.Machinery.RF_REPEATER_PLANT,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # sawmill
    MRecipe(
        {
            1: Input(tag_enum.StickTag.STEEL, is_tag=True),
            3: Input(id_enum.Cutter.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.ELECTRIC_MOTOR),
            6: Input("minecraft:redstone"),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input("minecraft:redstone"),
        },
        id_enum.Machinery.SAWMILL,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # seawater pump
    MRecipe(
        {
            0: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            1: Input(id_enum.FluidPipe.CHEMICAL),
            2: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            3: Input("minecraft:bucket"),
            4: Input(id_enum.Machinery.PUMP),
            5: Input(id_enum.ELECTRIC_MOTOR),
            6: Input("minecraft:iron_trapdoor"),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input("minecraft:iron_trapdoor"),
        },
        id_enum.Machinery.SEAWATER_PUMP,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # shocker
    MRecipe(
        {
            1: Input(id_enum.Coils.LARGE_COPPER),
            3: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            4: Input("minecraft:cyan_terracotta"),
            5: Input(tag_enum.PlateTag.INVAR, is_tag=True),
            7: Input(id_enum.MACHINERY_BASE_LIGHT),
        },
        id_enum.Machinery.SHOCKER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # small chemical reactor
    MRecipe(
        {
            0: Input(tag_enum.StickTag.STEEL, is_tag=True),
            1: Input(id_enum.ELECTRIC_MOTOR),
            2: Input(tag_enum.StickTag.STEEL, is_tag=True),
            3: Input(id_enum.Tank.STEEL),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.Tank.STEEL),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.SMALL_CHEMICAL_REACTOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # solar panel
    MRecipe(
        {
            1: Input("skybluetech:solar_panel_pane"),
            4: Input(tag_enum.StickTag.TIN, is_tag=True),
            7: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.SOLAR_PANEL,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # specialized growth base
    MRecipe(
        {
            1: Input("minecraft:hopper"),
            3: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            4: Input("minecraft:chest"),
            5: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            6: Input(id_enum.FluidPipe.CHEMICAL),
            7: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            8: Input(id_enum.FluidPipe.CHEMICAL),
        },
        id_enum.Machinery.SPECIALIZED_GROWTH_BASE,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # specialized growth chamber
    MRecipe(
        {
            0: Input("minecraft:glass_pane"),
            1: Input("minecraft:lantern"),
            2: Input("minecraft:glass_pane"),
            3: Input(id_enum.HEAT_EXCHANGER),
            5: Input("minecraft:glass_pane"),
            6: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            7: Input("minecraft:moss_block"),
            8: Input(tag_enum.PlateTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.SPECIALIZED_GROWTH_CHAMBER,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # template assembler
    MRecipe(
        {
            0: Input("minecraft:redstone"),
            1: Input("minecraft:piston"),
            2: Input("minecraft:redstone"),
            3: Input(tag_enum.PlateTag.TIN, is_tag=True),
            4: Input(id_enum.Machinery.COMPRESSOR),
            5: Input(tag_enum.PlateTag.TIN, is_tag=True),
            6: Input(tag_enum.IngotTag.STEEL, is_tag=True),
            7: Input(id_enum.REDSTONEFLUX_CORE),
            8: Input(tag_enum.IngotTag.STEEL, is_tag=True),
        },
        id_enum.Machinery.TEMPLATE_ASSEMBLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        16,
    ),
    # tesla plant (core recipe maybe too easy)
    MRecipe(
        {
            0: Input(tag_enum.StickTag.INVAR, is_tag=True),
            1: Input(id_enum.Coils.COPPER),
            2: Input(tag_enum.StickTag.INVAR, is_tag=True),
            4: Input(id_enum.Plates.HDPE),
            6: Input(id_enum.Plates.HDPE),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(id_enum.Plates.HDPE),
        },
        id_enum.Machinery.TESLA_PLANT,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # thermal cracker
    MRecipe(
        {
            1: Input("minecraft:brewing_stand"),
            3: Input(id_enum.FluidPipe.ULTRAHEATINUM),
            4: Input(id_enum.MACHINERY_FRAME),
            5: Input(id_enum.FluidPipe.ULTRAHEATINUM),
            6: Input(tag_enum.PlateTag.ULTRAHEATINUM, is_tag=True),
            7: Input(tag_enum.PlateTag.COPPER, is_tag=True),
            8: Input(tag_enum.PlateTag.ULTRAHEATINUM, is_tag=True),
        },
        id_enum.Machinery.THERMAL_CRACKER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        8,
    ),
    # thermal generator
    MRecipe(
        {
            1: Input("minecraft:furnace"),
            3: Input(tag_enum.PlateTag.TIN, is_tag=True),
            4: Input(id_enum.REDSTONEFLUX_CORE),
            5: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input("minecraft:copper_ingot"),
        },
        id_enum.Machinery.THERMAL_GENERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
    # vacuum freezer structure
    MRecipe(
        {
            0: Input(id_enum.Tank.STEEL),
            1: Input(id_enum.AIR_COMPRESS_UNIT),
            2: Input(id_enum.Tank.STEEL),
            3: Input(id_enum.HEAT_EXCHANGER),
            4: Input(id_enum.VacuumFreezer.FRAME),
            5: Input(id_enum.HEAT_EXCHANGER),
            6: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
            7: Input(id_enum.ControlCircuit.ADVANCED),
            8: Input(tag_enum.PlateTag.ALUMINUM, is_tag=True),
        },
        id_enum.VacuumFreezer.CONTROLLER,
        MRecipe.LEVEL_INVAR,
        MRecipe.LEVEL_INVAR,
        24,
    ),
    # wind generator
    MRecipe(
        {
            1: Input(tag_enum.StickTag.IRON, is_tag=True),
            3: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            4: Input(tag_enum.StickTag.IRON, is_tag=True),
            5: Input(tag_enum.PlateTag.STEEL, is_tag=True),
            6: Input(tag_enum.PlateTag.TIN, is_tag=True),
            7: Input(id_enum.MACHINERY_BASE_LIGHT),
            8: Input(tag_enum.PlateTag.TIN, is_tag=True),
        },
        id_enum.Machinery.WIND_GENERATOR,
        MRecipe.LEVEL_IRON,
        MRecipe.LEVEL_IRON,
        8,
    ),
)


def get_wrench_level(wrench_item):
    # type: (Item) -> int
    tags = wrench_item.GetBasicInfo().tags
    if Wrench.INVAR in tags:
        return MRecipe.LEVEL_INVAR
    elif Wrench.IRON in tags:
        return MRecipe.LEVEL_IRON
    return 0


def get_pincer_level(pincer_item):
    # type: (Item) -> int
    tags = pincer_item.GetBasicInfo().tags
    if Pincer.INVAR in tags:
        return MRecipe.LEVEL_INVAR
    elif Pincer.IRON in tags:
        return MRecipe.LEVEL_IRON
    return 0
