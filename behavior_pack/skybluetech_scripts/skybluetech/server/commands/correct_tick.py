# coding=utf-8
from skybluetech_scripts.tooldelta.events.server import CustomCommandTriggerServerEvent
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from ..machinery.core.pool import cached_machines
from .register import RegisterCommand


@RegisterCommand("sybluetech:correct_tick")
def correct_tick(event):
    # type: (CustomCommandTriggerServerEvent) -> None
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    corrected = 0
    for machine in cached_machines.values():
        if not machine.use_global_tick:
            continue
        data = block_info.GetBlockEntityData(machine.dim, machine.xyz)
        tick = (data or {}).get("_tick")
        if not isinstance(tick, dict) or tick.get("__value__") != 1:
            continue
        tick["__value__"] = 0
        if block_info.SetBlockEntityData(machine.dim, machine.xyz, data):
            corrected += 1

    event.SetReturnMsg("commands.skybluetech.correct_tick.success")
    event.SetReturnParams(str(corrected))
