# coding=utf-8
from skybluetech_scripts.skybluetech.client.ui.recipe_checker import CheckRecipe
from skybluetech_scripts.skybluetech.common.define import id_enum
from skybluetech_scripts.skybluetech.common.machinery_def.bedrock_lava_drill import (
    STRUCTURE_PALETTE,
)
from skybluetech_scripts.skybluetech.common.machinery_def.seawater_pump import (
    STRUCTURE_PALETTE as SEAWATER_RESERVOIR_SP,
)
from skybluetech_scripts.skybluetech.common.mini_jei import CategoryType

from ...define import (
    MachineryWorkstationRecipePage,
    MultiBlockStructureModelPage,
    PageGroup,
    TextPage,
    UnfinishedItemName,
)

air_compressor = PageGroup(
    "air_compressor_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.AIR_COMPRESSOR),
            '空气压缩机可以吸收并压缩<text color="§2" t="本维度的空气">。\n\n目前仅能在主世界收集<text color="§9" t="压缩空气">。',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.AIR_COMPRESSOR),
    ],
)

bedrock_lava_drill = PageGroup(
    "bedrock_lava_drill_description",
    [
        TextPage(
            "基岩熔岩钻",
            '基岩熔岩钻是一种<text color="§b" t="多方块结构机器">， 可以在基岩层处开采<text color="§4" t="深层熔岩">； 使用<link id="scepter" text="多方块结构手杖">可快速建造。\n\n深层熔岩可以进一步被离心成几种熔岩， 进而被离心为熔融金属和其它成分。 控制器必须放在 Y ≤ 5 的位置， 并且正下方要紧贴一块基岩。',
            hyperlink_cbs={
                "scepter": lambda _: CheckRecipe(id_enum.MULTIBLOCK_STRUCTURE_SCEPTER)
            },
        ),
        TextPage(
            "",
            '基岩熔岩钻需要先钻破顶层基岩才能把泵送管道送至深层熔岩层， 这意味着它在开始工作前至少需要安装一个<item id="{drill}"><style color="§c"><link id="drill" text="耐热钻头"><style color="R">到钻头槽位。\n\n钻头钻开顶层基岩层需要一定时间， <text color="§n" t="消耗一定量耐久">。 一旦其钻开了基岩层， 钻头的耐久就会被<text color="§2" t="停止消耗">， 基岩熔岩钻即开始泵出深层熔岩。\n\n基岩熔岩钻需要<text color="§c" t="各装 1 个">能量输入口和流体输出口。即使装了多个， 也只会各使用一个。'.format(
                drill=id_enum.DRILL_TOP_ULTRAHEATINUM
            ),
            hyperlink_cbs={
                "drill": lambda _: CheckRecipe(id_enum.DRILL_TOP_ULTRAHEATINUM)
            },
        ),
        TextPage(
            "",
            '每个区域的深层熔岩量是<text color="§n" t="有限的">， 你可以通过控制器界面查看该区域剩余熔岩储量。\n\n在安放机器前， 强烈推荐您先使用<text color="§d" t="深层熔岩谐振勘探器">探明此地的大致熔岩储量再搭建好熔岩钻！',
        ),
        MultiBlockStructureModelPage(
            id_enum.Machinery.BEDROCK_LAVA_DRILL_CONTROLLER, STRUCTURE_PALETTE
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.BEDROCK_LAVA_DRILL_CONTROLLER),
    ],
)

digger = PageGroup(
    "digger_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.DIGGER),
            '电力挖掘钻可消耗能量挖掘其钻尖所指向的方块。\n\n建议从侧面输入能量， 背对钻头的一面提取物品。\n\n<text color="§8" t="将两个面对面的钻头通电试试看？">',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.DIGGER),
    ],
)

farming_station = PageGroup(
    "farming_station_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.FARMING_STATION),
            '种植站可<text color="§2" t="自动收获并补种">其上方 5x5 范围内的作物， 你需要把种植站放在耕地或对应种植基质方块的下方。\n支持原版农作物、 地狱疣、 可可豆、 甘蔗、 仙人掌、 竹子、 缠怨藤， 以及棱花农夫乐事、 MI4C 神秘农业等的作物。\n\n可使用<item id={expansion_upgrader}>范围扩增升级模块扩展自动收割的面积。'.format(
                expansion_upgrader=id_enum.Upgraders.GENERIC_EXPANSION_UPGRADER
            ),
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.FARMING_STATION),
    ],
)

forester = PageGroup(
    "forester_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.FORESTER),
            '伐木机可以<text color="§2" t="自动砍伐">上方 17x17 范围内的树木且<text color="§2" t="自动补种树苗">。兼容绝大部分模组的树木。\n\n你可以在伐木机上方 5x1x5 的范围内填满泥土后再往上一格种满树苗， 然后给伐木机通电以等待收成。\n\n如果安装了<text color="§5" t="强化： 范围扩增">， 砍伐范围会迅速提升至 41x41！',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.FORESTER),
    ],
)

miner = PageGroup(
    "miner_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.MINER),
            '相比迷你采矿机， 采矿机<text color="§2" t="仅采掘矿物">， 不会采掘石头以及其他方块； 仍然只需要输入能量和润滑油就可开始采矿。\n\n采矿机<text color="§d" t="需要占用 3x2x3 的空间">才能放置， 从上侧边输入<link id="oil" text="润滑油">和能量， 上顶部输出矿产资源。\n\n其只能采集矿物， 无法手动指定更多方块种类。',
            hyperlink_cbs={
                "oil": lambda _: CheckRecipe(
                    id_enum.CommonOil.LUBRICANT, CategoryType.FLUID
                )
            },
        ),
        TextPage(
            "",
            '默认情况下， 采矿机将采集自身下方 33x64x33 立方体内的矿物。\n\n采矿机支持使用<text color="§6" t="机器升级">。特别地， 使用<item id="{expansion}"><link id="expansion" text="范围扩增升级">可以让它的采矿范围扩大到 49x64x49。'.format(
                expansion=id_enum.Upgraders.GENERIC_EXPANSION_UPGRADER
            ),
            hyperlink_cbs={
                "expansion": lambda _: CheckRecipe(
                    id_enum.Upgraders.GENERIC_EXPANSION_UPGRADER
                )
            },
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.MINER),
    ],
)

mini_miner = PageGroup(
    "mini_miner_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.MINI_MINER),
            '迷你采矿机是最简单的<text color="§3" t="采矿机">， 不需要搭建多方块结构， 只需要输入能量和<link id="oil" text="润滑油">即可开始采矿。\n\n它可以对下方 <text color="§9" t="16x64x16"> 的范围进行采矿。 对应地， 它无法进行更高级的采矿设置， 如接受时运或精准采集设置。',
            hyperlink_cbs={
                "oil": lambda _: CheckRecipe(
                    id_enum.CommonOil.LUBRICANT, CategoryType.FLUID
                )
            },
        ),
        TextPage(
            "",
            '迷你采矿机只会采掘<text color="§8" t="矿物和石头">， 不会采掘泥土、 砂砾和其它方块。\n\n如果迷你采掘机被放置到了之前被采掘的区域， 会进行<text color="§6" t="快进">以快进到之前的采掘进度。',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.MINI_MINER),
    ],
)

pump = PageGroup(
    "pump_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.PUMP),
            '电动泵消耗能量<text color="§9" t="抽取">其下方的流体方块的流体源， 可以使用流体管道导出。\n\n泵会寻找 16 格以内的的<text color="§3" t="流体源">； 如果安装了<text color="§5" t="强化： 范围扩增">， 搜寻范围会变为原来的 4 倍！',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.PUMP),
    ],
)

seawater_reservoir = PageGroup(
    "seawater_reservoir_description",
    [
        TextPage(
            "海水蓄水池",
            '<text color="§c" t="此多方块结构为实验性机器。">\n抽取盐水！ <item id="{seawater_pump}">海水泵可以从<text color="§9" t="海水蓄水池">中抽取淡盐水或原海水。使用<link id="scepter" text="多方块结构手杖">可快速建造， 建好后从能量输入口供电。\n\n'
            '把蓄水池建到<text color="§9" t="宽阔海域的水底">！ 界面上显示的「盐水浓度」是放置海水泵时统计到的周围水方块占比。水占比超过 30% 才有产出， 达到 60% 时抽取速率最高。\n\n'
            "可在海水泵界面切换淡盐水和原海水。切换前请停止供电， 并排空输出槽。".format(
                seawater_pump=id_enum.Machinery.SEAWATER_PUMP
            ),
            hyperlink_cbs={
                "scepter": lambda _: CheckRecipe(id_enum.MULTIBLOCK_STRUCTURE_SCEPTER)
            },
        ),
        MultiBlockStructureModelPage(
            id_enum.Machinery.SEAWATER_PUMP, SEAWATER_RESERVOIR_SP
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.SEAWATER_PUMP),
    ],
)
