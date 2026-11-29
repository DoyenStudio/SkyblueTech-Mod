# coding=utf-8
from copy import deepcopy

from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.tooldelta.srv import CF
from skybluetech_scripts.skybluetech.common.define.facing import DXYZ_FACING
from skybluetech_scripts.skybluetech.common.define.id_enum import TransmitBelt
from skybluetech_scripts.skybluetech.server.transmitters.item_pipe.logic import (
    _broadcast_pull_out,
)

from ...machinery.basic.base_machine import BaseMachine
from ...machinery.core import RegisterMachine
from .container import get_container_slots, read_slot, write_slot
from .occupancy import ITEM_TYPE, get_belt_entities
from .utils import get_belt_direction

EXTRACT_INTERVAL_TICKS = 40
ITEM_SPAWN_OFFSET = 0.25
TICK_DATA_KEY = "extractor_belt_ticks"


def _extract_item(dim, belt_pos, container_pos, access_facing):
    # type: (int, tuple[int, int, int], tuple[int, int, int], int) -> None
    block_name, slots = get_container_slots(dim, container_pos, access_facing, False)
    for slot in slots:
        item, snapshot = read_slot(dim, container_pos, slot)
        if item is None:
            continue
        # 事件可以修改取出物品的嵌套数据，余量需在广播前独立保存。
        remainder = deepcopy(item)
        remainder.count -= 1
        piece = item.copy()
        piece.count = 1
        if not _broadcast_pull_out(dim, container_pos, slot, piece, block_name):
            continue
        # 源容器位于取货口一侧，沿该方向偏移生成位置。
        drop_pos = (
            belt_pos[0] + 0.5 + (container_pos[0] - belt_pos[0]) * ITEM_SPAWN_OFFSET,
            belt_pos[1] + 0.125,
            belt_pos[2] + 0.5 + (container_pos[2] - belt_pos[2]) * ITEM_SPAWN_OFFSET,
        )
        entity_id = GetServer().CreateEngineItemEntity(piece.marshal(), dim, drop_pos)
        if entity_id is None:
            return
        CF.CreateActorMotion(entity_id).SetMotion((0, 0, 0))
        # 只有创建成功才扣减；写回失败或源槽已改变时，撤销本次掉落物。
        if not write_slot(
            dim, container_pos, slot, block_name, snapshot,
            remainder if remainder.count > 0 else None,
        ):
            GetServer().DestroyEntity(entity_id)
        return


@RegisterMachine
class ExtractorBelt(BaseMachine):
    block_name = TransmitBelt.EXTRACTOR
    use_global_tick = True
    is_non_energy_machine = True
    store_rf_max = 0
    energy_io_mode = (2, 2, 2, 2, 2, 2)

    def __init__(self, dim, x, y, z, block_entity_data):
        super(ExtractorBelt, self).__init__(dim, x, y, z, block_entity_data)
        self._ticks = (self.bdata[TICK_DATA_KEY] or 0) % EXTRACT_INTERVAL_TICKS
        self.handler.SubscribeOnSlowTicking(self._on_ticking)
        self.handler.LimitSlowTickDelay(EXTRACT_INTERVAL_TICKS - self._ticks)

    def _on_ticking(self, elapsed_ticks):
        pos = self.xyz
        ticks = self._ticks + elapsed_ticks
        self._ticks = self.bdata[TICK_DATA_KEY] = ticks % EXTRACT_INTERVAL_TICKS
        self.handler.LimitSlowTickDelay(EXTRACT_INTERVAL_TICKS - self._ticks)
        if ticks < EXTRACT_INTERVAL_TICKS:
            return
        if any(
            type_id == ITEM_TYPE
            for _, type_id in get_belt_entities(self.dim, pos, self.block_name)
        ):
            return
        direction = get_belt_direction(self.dim, pos)
        if direction is None:
            return
        dx, dz = direction
        container_pos = (pos[0] - dx, pos[1], pos[2] - dz)
        access_facing = DXYZ_FACING[(-dx, 0, -dz)]
        _extract_item(self.dim, pos, container_pos, access_facing)
