# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.internal import GetServer
from mod.server.extraServerApi import GetMinecraftEnum
from skybluetech_scripts.tooldelta.define import Item

from skybluetech_scripts.tooldelta.events.server import (
    DestroyBlockEvent,
    ServerPlayerTryDestroyBlockEvent,
)

from ...common.define import id_enum
from ...common.define.machinery import LAYERED_MACHINE_HEIGHTS

GameType = GetMinecraftEnum().GameType

CARDINAL_BLOCKS = id_enum.Machinery.all() | {id_enum.RESIN_COLLECTOR, id_enum.FAMICOM}
LAYERED_DROPS = {base: base for base in LAYERED_MACHINE_HEIGHTS}
LAYERED_DROPS[id_enum.Machinery.INDUSTRIAL_CENTRIFUGE_UPSIDE] = id_enum.Machinery.INDUSTRIAL_CENTRIFUGE
CARDINAL_BLOCKS.difference_update(LAYERED_DROPS)
# 采矿机由自身 OnDestroy 按 (dim, base_pos) 去重掉落，避免连锁挖掘触发多次掉落。
LAYERED_DROPS.pop(id_enum.Machinery.MINER, None)


@DestroyBlockEvent.Listen()
def on_layered_machine_destroyed(event):
    base = LAYERED_DROPS.get(event.fullName)
    if base is None or CF.CreateGame(LEVEL_ID).GetPlayerGameType(event.playerId) == GameType.Creative:
        return
    pos = (event.x + 0.5, event.y + 0.5, event.z + 0.5)
    GetServer().CreateEngineItemEntity(Item(base, count=1).marshal(), event.dimensionId, pos)


@ServerPlayerTryDestroyBlockEvent.Listen()
def onTryDestroyBlock(event):
    # type: (ServerPlayerTryDestroyBlockEvent) -> None
    # TODO: BUG: 不需要正确的工具也能挖机器
    if event.fullName in CARDINAL_BLOCKS:
        if CF.CreateGame(LEVEL_ID).GetPlayerGameType(event.playerId) == GameType.Creative:
            return
        event.spawnResources = False
        GetServer().CreateEngineItemEntity(Item(event.fullName).marshal(), event.dimensionId, (event.x + 0.5, event.y + 0.5, event.z + 0.5))
