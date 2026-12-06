# coding=utf-8
import math
import time

from common.minecraftEnum import PxActorFlag, PxRigidBodyFlag
from skybluetech_scripts.tooldelta.events.server import (
    AddEntityServerEvent,
    EntityRemoveEvent,
    OnSimTickServerEvent,
)
from skybluetech_scripts.tooldelta.extensions.entity_utils_server import (
    GetEntityDimension,
    GetOnlinePlayers,
)
from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

from ....common.define.id_enum import Machinery
from ....common.events.machinery.electromagnet import (
    MagnetRiderCarry,
    MagnetStructureDestroy,
    MagnetStructurePose,
    MagnetStructureRequestSync,
    MagnetStructureSync,
)
from ....common.machinery_def.electromagnet import (
    ACCEL_PER_TICK,
    DECEL_DISTANCE,
    K_ENTITY_RECORD,
    K_ENTITY_RUNTIME,
    MAGNET_STRUCTURE_ENTITY,
    MAX_SPEED_PER_TICK,
    PHYSX_DYNAMIC_FRICTION,
    PHYSX_REMOTE_SYNC_DISTANCE,
    PHYSX_RESTITUTION,
    PHYSX_STATIC_FRICTION,
    STOP_EPSILON,
    VELOCITY_EPSILON,
)
from .magnet_block_snapshot import (
    capture_and_clear_structure,
    is_replaceable_block,
    restore_structure,
)

_IDENTITY_QUAT = (0.0, 0.0, 0.0, 1.0)
_PERSIST_INTERVAL_TICKS = 20
_ORPHAN_GRACE_TICKS = 40

_instances_by_lifecycle = {}  # type: dict[str, MagnetStructureInstance]
_instances_by_entity = {}  # type: dict[str, MagnetStructureInstance]
_pending_by_entity = {}  # type: dict[str, MagnetStructureInstance]
_spawning_inst = [None]  # 兼容 CreateEngineEntityByTypeStr 同步触发 AddEntityServerEvent
_lifecycle_seq = [0]
_rider_prev = {}  # type: dict[str, tuple[float, float]]


def _compute_physx_probe(aabbs, slide_dir):
    """计算沿 slide_dir 射线命中刚体最外侧端面的中心相对 spawn_pos 偏移。"""
    if not aabbs or not slide_dir:
        return None
    axis = 0 if slide_dir[0] else (1 if slide_dir[1] else 2)
    sign = 1 if slide_dir[axis] > 0 else -1
    best_key = None
    best_point = None
    for (sx, sy, sz), (ex, ey, ez) in aabbs:
        cx = (sx + ex) * 0.5
        cy = (sy + ey + 1.0) * 0.5
        cz = (sz + ez) * 0.5
        if axis == 0:
            face = (sx - 0.5) if sign > 0 else (ex + 0.5)
            pt = (face, cy, cz)
        elif axis == 1:
            face = float(sy) if sign > 0 else float(ey + 1.0)
            pt = (cx, face, cz)
        else:
            face = (sz - 0.5) if sign > 0 else (ez + 0.5)
            pt = (cx, cy, face)
        key = -face * sign
        if best_key is None or key > best_key:
            best_key = key
            best_point = pt
    return best_point


def _next_lifecycle_id(em_pos):
    _lifecycle_seq[0] += 1
    return "em_%d_%d_%d_%d_%d" % (
        em_pos[0],
        em_pos[1],
        em_pos[2],
        int(time.time() * 1000) & 0xFFFFFF,
        _lifecycle_seq[0],
    )


def _players_in_dim(dim):
    out = []
    for pid in GetOnlinePlayers() or ():
        if GetEntityDimension(pid) == dim:
            out.append(pid)
    return out


def _world_cell_blocked(block_info, dim, cell):
    data = block_info.GetBlockNew(cell, dim)
    if not data:
        return True
    name = data.get("name", "")
    if is_replaceable_block(name):
        return False
    col = block_info.GetBlockCollision(cell, dim)
    if col is None:
        return True
    if isinstance(col, dict):
        lo = col.get("min")
        hi = col.get("max")
        if lo and hi:
            return (hi[0] > lo[0]) and (hi[1] > lo[1]) and (hi[2] > lo[2])
        return False
    if isinstance(col, (list, tuple)):
        return len(col) > 0
    return bool(col)


class MagnetStructureInstance(object):
    def __init__(
        self,
        lifecycle_id,
        dim,
        em_pos,
        anchor_pos,
        slide_dir,
        stroke_length,
        start_offset,
        offset,
        snapshots,
        palette_data,
        spawn_pos,
        bbox_offset,
        aabbs,
        leading_pos,
        leading_neg,
        entity_id=None,
    ):
        self.lifecycle_id = lifecycle_id
        self.dim = int(dim)
        self.em_pos = tuple(int(v) for v in em_pos)
        self.anchor_pos = tuple(int(v) for v in anchor_pos)
        self.slide_dir = tuple(int(v) for v in slide_dir)
        self.stroke_length = int(stroke_length)
        self.start_offset = float(start_offset)
        self.offset = float(offset)
        self.velocity = 0.0
        self.snapshots = snapshots
        self.palette_data = palette_data
        self.spawn_pos = tuple(float(v) for v in spawn_pos)
        self.bbox_offset = tuple(float(v) for v in bbox_offset)
        self.aabbs = aabbs
        self.physx_probe = _compute_physx_probe(aabbs, self.slide_dir)
        self.leading_pos = leading_pos
        self.leading_neg = leading_neg
        self.entity_id = entity_id
        self.physx_ready = False
        self.disassembled = False
        self.blocked = False
        self._persist_ticks = 0
        self._orphan_ticks = 0
        self._last_synced_offset = None
        self._last_synced_vel = None

    @property
    def block_count(self):
        return len(self.snapshots)

    def current_world_pos(self):
        delta = self.offset - self.start_offset
        return (
            self.spawn_pos[0] + self.slide_dir[0] * delta,
            self.spawn_pos[1] + self.slide_dir[1] * delta,
            self.spawn_pos[2] + self.slide_dir[2] * delta,
        )

    def to_record(self):
        return {
            "lifecycle_id": self.lifecycle_id,
            "dim": self.dim,
            "em_pos": list(self.em_pos),
            "anchor_pos": list(self.anchor_pos),
            "slide_dir": list(self.slide_dir),
            "stroke_length": self.stroke_length,
            "start_offset": self.start_offset,
            "snapshots": self.snapshots,
            "palette_data": self.palette_data,
            "spawn_pos": list(self.spawn_pos),
            "bbox_offset": list(self.bbox_offset),
            "aabbs": self.aabbs,
            "leading_pos": self.leading_pos,
            "leading_neg": self.leading_neg,
        }

    def save_record(self):
        if not self.entity_id:
            return
        extra = CF.CreateExtraData(self.entity_id)
        if not extra:
            return
        extra.SetExtraData(K_ENTITY_RECORD, self.to_record(), True)
        extra.SetExtraData(K_ENTITY_RUNTIME, {"offset": self.offset}, True)

    def save_runtime(self):
        if not self.entity_id:
            return
        extra = CF.CreateExtraData(self.entity_id)
        if extra:
            extra.SetExtraData(K_ENTITY_RUNTIME, {"offset": self.offset}, True)

    def build_physx(self):
        if not self.entity_id or self.physx_ready:
            return
        CF.CreateControlAi(self.entity_id).SetBlockControlAi(False, True)
        physx = CF.CreatePhysx(self.entity_id)
        if not physx:
            return
        if not physx.CreatePxActor():
            return
        physx.SetRigidBodyFlag(PxRigidBodyFlag.eKINEMATIC, True)
        physx.SetActorFlag(PxActorFlag.eDISABLE_GRAVITY, True)
        if hasattr(physx, "SetRemoteVisualSync"):
            physx.SetRemoteVisualSync(PHYSX_REMOTE_SYNC_DISTANCE, 0)

        for aabb in self.aabbs:
            (sx, sy, sz), (ex, ey, ez) = aabb
            # aabb 相对 anchor_pos，而 spawn_pos = (anchor_x + 0.5, anchor_y, anchor_z + 0.5)
            # 盒体世界中心相对 spawn_pos 的偏移：
            off_x = (sx + ex + 1) * 0.5 - 0.5
            off_y = (sy + ey + 1) * 0.5
            off_z = (sz + ez + 1) * 0.5 - 0.5
            hx = (ex - sx + 1) * 0.5
            hy = (ey - sy + 1) * 0.5
            hz = (ez - sz + 1) * 0.5
            physx.AddBoxGeometry(
                (off_x, off_y, off_z),
                hx,
                hy,
                hz,
                PHYSX_STATIC_FRICTION,
                PHYSX_DYNAMIC_FRICTION,
                PHYSX_RESTITUTION,
            )
        self.physx_ready = True
        self._apply_entity_pose(force_sync=True)

    def send_full_sync(self, player_ids=None):
        if not self.entity_id or self.disassembled:
            return
        targets = player_ids if player_ids is not None else _players_in_dim(self.dim)
        if not targets:
            return
        evt = MagnetStructureSync(
            self.entity_id,
            self.lifecycle_id,
            self.dim,
            self.spawn_pos,
            self.slide_dir,
            self.bbox_offset,
            self.offset,
            self.velocity,
            self.palette_data,
            self.start_offset,
            self.physx_probe,
        )
        evt.sendMulti(targets)
        self._last_synced_offset = self.offset
        self._last_synced_vel = self.velocity

    def _apply_entity_pose(self, force_sync=False):
        if not self.entity_id or self.disassembled:
            return
        pos = self.current_world_pos()
        CF.CreatePos(self.entity_id).SetPos(pos)
        if self.physx_ready:
            physx = CF.CreatePhysx(self.entity_id)
            if physx:
                physx.SetKinematicTarget(pos, _IDENTITY_QUAT)

        need_sync = force_sync
        if not need_sync:
            if self._last_synced_offset is None or abs(self.offset - self._last_synced_offset) > 1e-4:
                need_sync = True
            elif self._last_synced_vel is None or abs(self.velocity - self._last_synced_vel) > 1e-4:
                need_sync = True
        if need_sync:
            targets = _players_in_dim(self.dim)
            if targets:
                MagnetStructurePose(
                    self.entity_id,
                    self.lifecycle_id,
                    self.offset,
                    self.velocity,
                ).sendMulti(targets)
            self._last_synced_offset = self.offset
            self._last_synced_vel = self.velocity

    def _clamp_for_obstacles(self, old_offset, new_offset):
        """
        前缘轮廓格点扫描：
        沿当前运动方向检测前缘方块即将跨入的世界整格；
        若存在实心障碍，精确钳制在障碍物外表面（零穿模），返回 (clamped_offset, blocked)。
        """
        step = new_offset - old_offset
        if abs(step) < 1e-7:
            return new_offset, False

        block_info = CF.CreateBlockInfo(LEVEL_ID)
        sign = 1 if step > 0.0 else -1
        leading = self.leading_pos if sign > 0 else self.leading_neg
        if not leading:
            return new_offset, False

        d = (
            self.slide_dir[0] * sign,
            self.slide_dir[1] * sign,
            self.slide_dir[2] * sign,
        )
        # 转换为沿实际运动方向 d 的非负进展坐标 progress
        prog_old = (old_offset - self.start_offset) * sign
        prog_new = (new_offset - self.start_offset) * sign

        # 当 progress 从 prog_old 推进到 prog_new (> prog_old)：
        # 只要 progress > k（k 为整数），前缘 rel 就会进入格子 anchor + rel + d * (k + 1)
        start_k = int(math.floor(prog_old + 1e-6))
        end_k = int(math.ceil(prog_new - 1e-6)) - 1
        if end_k < start_k:
            end_k = start_k

        for k in range(start_k, end_k + 1):
            enter_step = k + 1
            for rel in leading:
                cell = (
                    self.anchor_pos[0] + int(rel[0]) + d[0] * enter_step,
                    self.anchor_pos[1] + int(rel[1]) + d[1] * enter_step,
                    self.anchor_pos[2] + int(rel[2]) + d[2] * enter_step,
                )
                if _world_cell_blocked(block_info, self.dim, cell):
                    # 若尚未跨过边界 k，钳制到 k；若已在 (k, k+1) 半格中且该格被硬塞方块，则停在原位
                    clamped_prog = float(k) if prog_old <= float(k) + 1e-6 else prog_old
                    clamped_offset = self.start_offset + clamped_prog * sign
                    return clamped_offset, True

        return new_offset, False

    def step_toward(self, target_offset):
        """
        按 4 格/秒上限 + 平滑缓动向 target_offset 推进 1 tick。
        返回 settled (bool)：是否已停稳在 target_offset。
        """
        if self.disassembled:
            return True
        self._orphan_ticks = 0

        error = float(target_offset) - self.offset
        if abs(error) <= STOP_EPSILON and abs(self.velocity) <= VELOCITY_EPSILON:
            self.offset = float(target_offset)
            self.velocity = 0.0
            self.blocked = False
            self._apply_entity_pose(force_sync=False)
            return True

        # 缓动目标速度：远距离匀速 4 格/s，靠近目标进入 DECEL_DISTANCE 后平滑减速
        dist = abs(error)
        sign = 1.0 if error > 0.0 else -1.0
        if dist >= DECEL_DISTANCE:
            desired_vel = sign * MAX_SPEED_PER_TICK
        else:
            ratio = dist / DECEL_DISTANCE
            # 二次根/平滑折线保证收尾既柔和又不拖沓
            speed = MAX_SPEED_PER_TICK * max(0.12, ratio)
            desired_vel = sign * min(speed, dist)

        dv = desired_vel - self.velocity
        if abs(dv) > ACCEL_PER_TICK:
            self.velocity += ACCEL_PER_TICK if dv > 0.0 else -ACCEL_PER_TICK
        else:
            self.velocity = desired_vel

        proposed = self.offset + self.velocity
        # 防止单步越过目标点
        if (error > 0.0 and proposed > target_offset) or (error < 0.0 and proposed < target_offset):
            proposed = float(target_offset)

        clamped, blocked = self._clamp_for_obstacles(self.offset, proposed)
        self.blocked = blocked
        if blocked:
            self.offset = clamped
            self.velocity = 0.0
        else:
            self.offset = clamped

        self._apply_entity_pose(force_sync=blocked)

        self._persist_ticks += 1
        if self._persist_ticks >= _PERSIST_INTERVAL_TICKS or blocked:
            self._persist_ticks = 0
            self.save_runtime()

        settled = (
            not blocked
            and abs(float(target_offset) - self.offset) <= STOP_EPSILON
            and abs(self.velocity) <= VELOCITY_EPSILON
        )
        if settled:
            self.offset = float(target_offset)
            self.velocity = 0.0
            self._apply_entity_pose(force_sync=True)
        return settled

    def disassemble(self, snap_offset=None):
        """解组装落格还原为真实方块并销毁载体实体。"""
        if self.disassembled:
            return True
        self.disassembled = True
        if snap_offset is None:
            grid_offset = int(math.floor(self.offset + 0.5))
        else:
            grid_offset = int(round(snap_offset))
        grid_delta = grid_offset - int(round(self.start_offset))

        eid = self.entity_id
        _instances_by_lifecycle.pop(self.lifecycle_id, None)
        if eid:
            _instances_by_entity.pop(eid, None)
            _pending_by_entity.pop(eid, None)

        targets = _players_in_dim(self.dim)
        if eid and targets:
            MagnetStructureDestroy(eid, self.lifecycle_id).sendMulti(targets)

        restore_structure(
            self.dim,
            self.anchor_pos,
            self.slide_dir,
            grid_delta,
            self.snapshots,
        )

        if eid:
            GetServer().DestroyEntity(eid)
        return True


def get_by_lifecycle(lifecycle_id):
    if not lifecycle_id:
        return None
    inst = _instances_by_lifecycle.get(lifecycle_id)
    if inst is not None and inst.disassembled:
        return None
    return inst


def assemble_structure(dim, em_pos, axis_info):
    """装配动态结构，生成载体实体并初始化 PhysX 与客户端同步。"""
    positions = axis_info["positions"]
    slide_dir = axis_info["slide_dir"]
    stroke_length = axis_info["stroke_length"]
    start_offset = float(axis_info["current_offset"])
    anchor_pos = axis_info["front_pos"]

    packed = capture_and_clear_structure(dim, positions, anchor_pos, slide_dir)
    if not packed["snapshots"]:
        return None

    lifecycle_id = _next_lifecycle_id(em_pos)
    inst = MagnetStructureInstance(
        lifecycle_id=lifecycle_id,
        dim=dim,
        em_pos=em_pos,
        anchor_pos=anchor_pos,
        slide_dir=slide_dir,
        stroke_length=stroke_length,
        start_offset=start_offset,
        offset=start_offset,
        snapshots=packed["snapshots"],
        palette_data=packed["palette_data"],
        spawn_pos=packed["spawn_pos"],
        bbox_offset=packed["bbox_offset"],
        aabbs=packed["aabbs"],
        leading_pos=packed["leading_pos"],
        leading_neg=packed["leading_neg"],
    )

    _spawning_inst[0] = inst
    try:
        eid = GetServer().CreateEngineEntityByTypeStr(
            MAGNET_STRUCTURE_ENTITY,
            inst.spawn_pos,
            (0.0, 0.0),
            dim,
        )
    finally:
        still_unclaimed = _spawning_inst[0] is inst
        _spawning_inst[0] = None

    if not eid:
        # 实体创建失败时立刻回滚方块，绝不丢方块
        restore_structure(dim, anchor_pos, slide_dir, 0, packed["snapshots"])
        return None

    inst.entity_id = eid
    _instances_by_lifecycle[lifecycle_id] = inst
    _instances_by_entity[eid] = inst
    inst.save_record()
    if still_unclaimed:
        # AddEntityServerEvent 将在后续异步触发，登记待绑定以便在事件内创建 PhysX 刚体
        _pending_by_entity[eid] = inst
    inst.send_full_sync()
    return inst


def _rehydrate_entity(entity_id, dim):
    extra = CF.CreateExtraData(entity_id)
    if not extra:
        return None
    record = extra.GetExtraData(K_ENTITY_RECORD)
    if not isinstance(record, dict) or not record.get("lifecycle_id"):
        return None
    lifecycle_id = record["lifecycle_id"]
    if lifecycle_id in _instances_by_lifecycle:
        existing = _instances_by_lifecycle[lifecycle_id]
        if existing.entity_id != entity_id:
            GetServer().DestroyEntity(entity_id)
        return existing

    runtime = extra.GetExtraData(K_ENTITY_RUNTIME) or {}
    offset = float(runtime.get("offset", record.get("start_offset", 0.0)))
    inst = MagnetStructureInstance(
        lifecycle_id=lifecycle_id,
        dim=int(record.get("dim", dim)),
        em_pos=record["em_pos"],
        anchor_pos=record["anchor_pos"],
        slide_dir=record["slide_dir"],
        stroke_length=record["stroke_length"],
        start_offset=record["start_offset"],
        offset=offset,
        snapshots=record["snapshots"],
        palette_data=record.get("palette_data"),
        spawn_pos=record["spawn_pos"],
        bbox_offset=record["bbox_offset"],
        aabbs=record.get("aabbs") or [],
        leading_pos=record.get("leading_pos") or [],
        leading_neg=record.get("leading_neg") or [],
        entity_id=entity_id,
    )
    _instances_by_lifecycle[lifecycle_id] = inst
    _instances_by_entity[entity_id] = inst
    inst.build_physx()
    inst.send_full_sync()
    return inst


@AddEntityServerEvent.Listen()
def _on_add_entity(event):
    if event.engineTypeStr != MAGNET_STRUCTURE_ENTITY:
        return
    eid = event.id
    spawning = _spawning_inst[0]
    if spawning is not None:
        _spawning_inst[0] = None
        spawning.entity_id = eid
        _instances_by_lifecycle[spawning.lifecycle_id] = spawning
        _instances_by_entity[eid] = spawning
        spawning.build_physx()
        return
    pending = _pending_by_entity.pop(eid, None)
    if pending is not None:
        pending.build_physx()
        pending.send_full_sync()
        return
    if eid in _instances_by_entity:
        inst = _instances_by_entity[eid]
        inst.build_physx()
        inst.send_full_sync()
        return
    _rehydrate_entity(eid, event.dimensionId)


@EntityRemoveEvent.Listen()
def _on_entity_remove(event):
    eid = event.id
    _pending_by_entity.pop(eid, None)
    inst = _instances_by_entity.pop(eid, None)
    if inst is not None and not inst.disassembled:
        if _instances_by_lifecycle.get(inst.lifecycle_id) is inst:
            _instances_by_lifecycle.pop(inst.lifecycle_id, None)


@MagnetStructureRequestSync.Listen()
def _on_client_request_sync(event):
    pid = event.player_id
    if not pid:
        return
    pdim = GetEntityDimension(pid)
    for inst in list(_instances_by_lifecycle.values()):
        if not inst.disassembled and inst.dim == pdim:
            inst.send_full_sync([pid])


@MagnetRiderCarry.Listen()
def _on_rider_carry(event):
    pid = event.player_id
    if not pid:
        return
    dx, dz = float(event.dx), float(event.dz)
    vy = float(event.vy)
    glued = bool(event.glued)
    eid = event.entity_id
    inst = _instances_by_entity.get(eid) if eid else None
    pdim = GetEntityDimension(pid)
    if inst is None or inst.disassembled or inst.dim != pdim:
        dx = 0.0
        dz = 0.0
        glued = False
    else:
        max_step = MAX_SPEED_PER_TICK * 2.0 + 0.15
        dx = max(-max_step, min(max_step, dx))
        dz = max(-max_step, min(max_step, dz))
        vy = max(-max_step - 0.5, min(max_step + 0.2, vy))

    prev_x, prev_z = _rider_prev.get(pid, (0.0, 0.0))
    if not (dx or dz or prev_x or prev_z or glued):
        return
    motion_comp = CF.CreateActorMotion(pid)
    if not motion_comp:
        return
    seen = motion_comp.GetMotion() or (0.0, 0.0, 0.0)
    friction = 0.91 if event.airborne else 0.546
    mx = seen[0] - friction * prev_x + dx
    mz = seen[2] - friction * prev_z + dz
    my = vy if glued else seen[1]
    motion_comp.SetMotion((mx, my, mz))
    if dx or dz:
        _rider_prev[pid] = (dx, dz)
    else:
        _rider_prev.pop(pid, None)


@OnSimTickServerEvent.Listen(priority=2)
def _on_sim_tick_orphan_guard(event):
    if not _instances_by_lifecycle:
        return
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    for inst in list(_instances_by_lifecycle.values()):
        if inst.disassembled:
            continue
        inst._orphan_ticks += 1
        if inst._orphan_ticks < _ORPHAN_GRACE_TICKS:
            continue
        data = block_info.GetBlockNew(inst.em_pos, inst.dim)
        if data is None:
            # 区块尚未加载，暂不拆除
            inst._orphan_ticks = 0
            continue
        if data.get("name") != Machinery.ELECTROMAGNET:
            inst.disassemble()
        else:
            inst._orphan_ticks = 0
