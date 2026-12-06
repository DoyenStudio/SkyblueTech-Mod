# coding=utf-8
from collections import deque

from skybluetech_scripts.tooldelta.extensions.entity_utils_server import (
    GetEntityDimension,
    GetEntityPosition,
    GetOnlinePlayers,
)
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

from ...common.define.facing import FACING_DIRECTION_TO_DXYZ, FACING_EN2NUM
from ...common.define.id_enum import Machinery
from ...common.machinery_def.electromagnet import (
    K_ACTIVE_LIFECYCLE,
    K_HELD_BLOCK_COUNT,
    K_REDSTONE_STRENGTH,
    MAX_BLOCKS,
    RF_PER_BLOCK,
    STORE_RF_MAX,
)
from .basic import BaseMachine
from .core import RegisterMachine
from .utils import magnet_structure_runtime as runtime
from .utils.magnet_structure_collector import (
    collect_magnetic_structure,
    detect_magnetic_axis,
)

_POWER_WINDOW_TICKS = 8
_IDLE_SCAN_INTERVAL = 10
_WARN_COOLDOWN_TICKS = 60


def _notify_nearby_players(dim, pos, message, radius=12.0):
    r2 = radius * radius
    px0, py0, pz0 = pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5
    for pid in GetOnlinePlayers() or ():
        if GetEntityDimension(pid) != dim:
            continue
        ppos = GetEntityPosition(pid)
        if not ppos:
            continue
        dx = ppos[0] - px0
        dy = ppos[1] - py0
        dz = ppos[2] - pz0
        if dx * dx + dy * dy + dz * dz <= r2:
            CF.CreateGame(pid).SetOneTipMessage(pid, message)


@RegisterMachine
class Electromagnet(BaseMachine):
    block_name = Machinery.ELECTROMAGNET
    use_global_tick = True
    store_rf_max = STORE_RF_MAX
    energy_io_mode = (0, 0, 0, 0, 0, 0)

    def __init__(self, dim, x, y, z, block_entity_data):
        super(Electromagnet, self).__init__(dim, x, y, z, block_entity_data)
        self.facing = None
        self.direction = None
        self.refresh_facing()

        strength = CF.CreateRedStone(LEVEL_ID).GetStrength(self.xyz, self.dim)
        if strength is None:
            strength = self.bdata[K_REDSTONE_STRENGTH] or 0
        self.redstone_strength = int(strength)
        self.bdata[K_REDSTONE_STRENGTH] = self.redstone_strength

        self.active_lifecycle = self.bdata[K_ACTIVE_LIFECYCLE] or ""
        self._held_block_count = int(self.bdata[K_HELD_BLOCK_COUNT] or 0)
        self._power_window = deque(maxlen=_POWER_WINDOW_TICKS)
        self._tick_counter = 0
        self._scan_requested = True
        self._last_warn_tick = -_WARN_COOLDOWN_TICKS

        self.handler.SubscribeOnTicking(self._on_ticking)
        self.handler.SubscribeOnBlockRedstoneStrengthChanged(self._on_redstone_changed)
        self.handler.SubscribeOnNeighborChanged(self._on_neighbor_changed)
        self.handler.SubscribeOnDestroy(self._on_destroy)

    def refresh_facing(self):
        states = CF.CreateBlockState(LEVEL_ID).GetBlockStates(self.xyz, self.dim)
        facing = states.get("minecraft:facing_direction") if states else None
        if facing not in FACING_DIRECTION_TO_DXYZ:
            return False
        if facing != self.facing:
            self.facing = facing
            self.direction = FACING_DIRECTION_TO_DXYZ[facing]
            front_face = FACING_EN2NUM[facing]
            # 除 front 面外的 5 个面均允许接收能源
            self.energy_io_mode = tuple(
                2 if face == front_face else 0 for face in range(6)
            )
        return True

    def _set_active_lifecycle(self, lifecycle_id):
        self.active_lifecycle = lifecycle_id or ""
        self.bdata[K_ACTIVE_LIFECYCLE] = self.active_lifecycle

    def _set_held_block_count(self, count):
        self._held_block_count = int(count)
        self.bdata[K_HELD_BLOCK_COUNT] = self._held_block_count

    def _get_active_structure(self):
        if not self.active_lifecycle:
            return None
        inst = runtime.get_by_lifecycle(self.active_lifecycle)
        if inst is None:
            self._set_active_lifecycle("")
        return inst

    def _consume_power_ratio(self, block_count):
        demand = max(1, int(block_count) * RF_PER_BLOCK)
        taken = self.TakeoutPower(demand)
        instant_ratio = min(1.0, float(taken) / float(demand))
        # 当存电充裕（单 tick 足额扣满）且窗口此前为空或满载时快速保持 1.0；
        # 存电耗尽进入部分供电态时通过滑动窗口平滑多 tick 线缆节拍
        if instant_ratio >= 1.0 and self.store_rf >= demand:
            self._power_window.clear()
            self._power_window.append(1.0)
            return 1.0
        self._power_window.append(instant_ratio)
        return sum(self._power_window) / float(len(self._power_window))

    def _try_assemble(self):
        if not self.direction:
            return None
        axis_info, err = collect_magnetic_structure(self.dim, self.xyz, self.direction)
        if err == "too_many_blocks":
            if self._tick_counter - self._last_warn_tick >= _WARN_COOLDOWN_TICKS:
                self._last_warn_tick = self._tick_counter
                _notify_nearby_players(
                    self.dim,
                    self.xyz,
                    "§c电磁铁带动方块超过上限（%d 格）" % MAX_BLOCKS,
                )
            return None
        if err is not None or axis_info is None:
            return None
        inst = runtime.assemble_structure(self.dim, self.xyz, axis_info)
        if inst is not None:
            self._set_active_lifecycle(inst.lifecycle_id)
            self._set_held_block_count(inst.block_count)
            self._power_window.clear()
        return inst

    def _on_redstone_changed(self, event):
        strength = int(event.newStrength)
        if strength != self.redstone_strength:
            self.redstone_strength = strength
            self.bdata[K_REDSTONE_STRENGTH] = strength
            self._scan_requested = True

    def _on_neighbor_changed(self, event):
        self._scan_requested = True

    def _on_destroy(self):
        inst = self._get_active_structure()
        if inst is not None:
            inst.disassemble()
        self._set_active_lifecycle("")
        self._set_held_block_count(0)

    def _tick_active_structure(self, inst, powered):
        stroke = float(inst.stroke_length)
        if not powered:
            # 未通红石：无需耗电，免费平滑滑回 S 端（offset = 0）
            self._power_window.clear()
            settled = inst.step_toward(0.0)
            if settled:
                inst.disassemble(snap_offset=0)
                self._set_active_lifecycle("")
                self._set_held_block_count(0)
            return

        # 通红石：按 (当前可用供能速率 / 最大需求) 决定目标位置并缓动趋近
        ratio = self._consume_power_ratio(inst.block_count)
        target_offset = stroke * ratio
        settled = inst.step_toward(target_offset)

        # 仅当到达两端点（N 端或完全无电退回 S 端）且停稳时才落格复原为真实方块
        if settled and ratio >= 0.999 and abs(inst.offset - stroke) <= 0.01:
            self._set_held_block_count(inst.block_count)
            inst.disassemble(snap_offset=inst.stroke_length)
            self._set_active_lifecycle("")
        elif settled and ratio <= 0.001 and abs(inst.offset) <= 0.01:
            self._set_held_block_count(0)
            inst.disassemble(snap_offset=0)
            self._set_active_lifecycle("")

    def _tick_idle(self, powered):
        # 若通红石且当前正吸持在 N 端，持续消耗吸持能耗；供电不足时立刻装配滑退
        if powered and self._held_block_count > 0:
            ratio = self._consume_power_ratio(self._held_block_count)
            if ratio < 0.999:
                inst = self._try_assemble()
                if inst is not None:
                    self._power_window.append(ratio)
                    target = float(inst.stroke_length) * ratio
                    inst.step_toward(target)
                else:
                    self._set_held_block_count(0)
                return

        if not self._scan_requested and (self._tick_counter % _IDLE_SCAN_INTERVAL) != 0:
            return
        self._scan_requested = False

        axis_info = detect_magnetic_axis(self.dim, self.xyz, self.direction)
        if axis_info is None:
            if self._held_block_count > 0:
                self._set_held_block_count(0)
            return

        cur_offset = axis_info["current_offset"]
        stroke = axis_info["stroke_length"]

        if not powered:
            self._set_held_block_count(0)
            # 未通红石默认应吸住 S 端（current_offset == 0）；若吸住了 N 端或中间则立即滑回 S 端
            if cur_offset != 0:
                inst = self._try_assemble()
                if inst is not None:
                    inst.step_toward(0.0)
            return

        # 通红石状态
        if cur_offset == stroke:
            # 已经在 N 端对齐：确保记录有效方块数以维持吸持能耗
            if self._held_block_count <= 0:
                full_info, err = collect_magnetic_structure(self.dim, self.xyz, self.direction)
                if err is None and full_info is not None:
                    self._set_held_block_count(len(full_info["positions"]))
            return

        # 未在 N 端且通红石：只要电磁铁内有电即可启动拉动
        if self.store_rf > 0:
            inst = self._try_assemble()
            if inst is not None:
                ratio = self._consume_power_ratio(inst.block_count)
                inst.step_toward(float(inst.stroke_length) * ratio)

    def _on_ticking(self):
        self._tick_counter += 1
        if not self.refresh_facing():
            return
        powered = self.redstone_strength > 0
        inst = self._get_active_structure()
        if inst is not None:
            self._tick_active_structure(inst, powered)
        else:
            self._tick_idle(powered)
