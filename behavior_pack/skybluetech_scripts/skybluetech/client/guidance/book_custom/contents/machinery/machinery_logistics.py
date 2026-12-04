# coding=utf-8
from skybluetech_scripts.skybluetech.common.define import id_enum
from skybluetech_scripts.skybluetech.client.ui.recipe_checker import CheckRecipe

from ...define import (
    MachineryWorkstationRecipePage,
    PageGroup,
    TextPage,
    UnfinishedItemName,
)

fluid_avg_splitter = PageGroup(
    "fluid_avg_splitter_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.FLUID_AVG_SPLITTER),
            '流体均分阀可以<text color="§1" t="均分">输入的流体到接出的多条管道中。\n\n将一条管道直连到均分阀作为<text color="§9" t="供液管道">； 再将剩下的管道连接到均分阀并用<link id="wrench" text="管道扳手">调整为<text color="§c" t="抽取模式">， 就可以实现流体 2~5 分流了。\n\n均分阀本身可以存储 (2000+2000*6)mB 流体。',
            hyperlink_cbs={"wrench": lambda _: CheckRecipe(id_enum.TRANSMITTER_WRENCH)},
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.FLUID_AVG_SPLITTER),
    ],
)

fluid_splitter = PageGroup(
    "fluid_splitter_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.FLUID_SPLITTER),
            '分流器是根据给定设置对流体进行<text color="§2" t="分类">的机器。\n它可以将标记上了颜色序号的流体类型发送到<text color="§2" t="拥有相同颜色编号">的流体管道输入口中。 其与物品分拣器的大致操作方式相同。',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.FLUID_SPLITTER),
    ],
)

item_splitter = PageGroup(
    "item_splitter_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.ITEM_SPLITTER),
            '物品分拣器是根据给定设置对物品进行<text color="§2" t="分类">的机器。\n它可以将标记上了颜色序号的物品类型发送到<text color="§2" t="拥有相同颜色编号">的物品管道输入口中。',
        ),
        TextPage(
            "",
            '例如， 我们需要从物品中分出钻石： \n\n打开物品分拣器界面， 点击 + 按钮新增一个分类选项， 将其颜色标记设置为<text color="§b" t="天蓝色">， 再将选项右侧的物品选项设置为需要分类的物品（例如钻石）。 使用<text color="§3" t="物品管道">连接分拣器和容器（例如箱子）， 将管道与分拣器连接处（管道入口）设置为<text color="§c" t="抽取模式">；',
        ),
        TextPage(
            "",
            '手持<text color="§5" t="传输设置扳手">点击容器与物品管道的连接处（管道出口）打开<text color="§5" t="传输设置界面">， 将其颜色标记也设置为<text color="§b" t="天蓝色">。\n这时候向物品分拣器输入钻石， 它就会向箱子发送钻石。 但如果输入的物品不是钻石， 分拣器不会处理物品而是会将其存入自身的缓存槽内。',
        ),
        TextPage(
            "",
            '需要<text color="§2" t="将更多物品分类">时， 可以重复上述步骤， 使用<text color="§9" t="不同的颜色标记">区分不同物品， 将不同物品通过不同颜色标记的管道出口发送到不同的容器内。',
        ),
        TextPage(
            "",
            '如果你只需要从物品中<text color="§2" t="分离出部分物品">， 可以使用<text color="§3" t="特化升级： 泛用物品过滤">， 将其插入到分拣器的升级槽内， 可以将所有<text color="§c" t="未在分类设置中">的物品全部发送到<text color="§c" t="红色标记（默认颜色标记）">的物品管道输入口中。',
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.ITEM_SPLITTER),
    ],
)

item_spreader = PageGroup(
    "item_spreader_description",
    [
        TextPage(
            UnfinishedItemName(id_enum.Machinery.ITEM_SPREADER),
            '普通的物品管道无法将物品均摊给各个容器， 物流分发机解决了这个问题。\n\n从物流分发机引出物品管道（即设置为抽取模式）， 然后连接需要进行物品分摊的容器（例如十几个<item id="{therm_generator}">火力发电机）， 为物流分发机提供能量， 它就可以自动将内含物品分发给各个容器了。'.format(
                therm_generator=id_enum.Machinery.THERMAL_GENERATOR
            ),
        ),
        MachineryWorkstationRecipePage(id_enum.Machinery.ITEM_SPREADER),
    ],
)
