# coding=utf-8
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.events.client import ClientBlockUseEvent

from ...common.define.id_enum import Machinery
from ...common.machinery_def.miner import LAYER_TO_CONTROLLER_OFFSET, MinerLayer


@ClientBlockUseEvent.Listen(priority=10)
def on_miner_use(event):
    # type: (ClientBlockUseEvent) -> None
    if event.blockName != Machinery.MINER:
        return
    _, aux = CF.CreateBlockInfo(LEVEL_ID).GetBlock((event.x, event.y, event.z)) or (None, 0)
    layer = aux & 7
    if layer == MinerLayer.CONTROLLER:
        return
    offset = LAYER_TO_CONTROLLER_OFFSET.get(layer)
    if offset is None:
        return
    cx = event.x + offset[0]
    cy = event.y + offset[1]
    cz = event.z + offset[2]
    ctrl_name, ctrl_aux = CF.CreateBlockInfo(LEVEL_ID).GetBlock((cx, cy, cz)) or (None, 0)
    if ctrl_name != Machinery.MINER or (ctrl_aux & 7) != MinerLayer.CONTROLLER:
        return
    event.x = cx
    event.y = cy
    event.z = cz
    event.aux = ctrl_aux
    # ToolDelta 按优先级从原生字典重建事件，必须同步改写 _orig
    # 才能让 define.py (priority=0) 把 _RUNTIME.GPos 记录为控制器坐标。
    event._orig["x"] = cx
    event._orig["y"] = cy
    event._orig["z"] = cz
    event._orig["aux"] = ctrl_aux
