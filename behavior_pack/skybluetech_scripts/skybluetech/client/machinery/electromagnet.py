# coding=utf-8
import sys
import time

from mod.client.extraClientApi import GetLocalPlayerId
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.events.client import (
    DimensionChangeClientEvent,
    GameRenderTickEvent,
    OnLocalPlayerStopLoading,
    PhysXPostSimulateClientEvent,
)
from skybluetech_scripts.tooldelta.general import ClientUninitCallback
from skybluetech_scripts.tooldelta.internal import GetClient
from skybluetech_scripts.tooldelta.utils.timer import ExecLater

from ...common.events.machinery.electromagnet import (
    MagnetRiderCarry,
    MagnetStructureDestroy,
    MagnetStructurePose,
    MagnetStructureRequestSync,
    MagnetStructureSync,
)
from ...common.machinery_def.electromagnet import (
    MAGNET_STRUCTURE_ENTITY,
    TICKS_PER_SECOND,
)

if sys.platform == "win32" and hasattr(time, "clock"):
    _clock = time.clock
else:
    _clock = time.time

_ATTACH_MAX_RETRIES = 20
_PROBE_MARGIN = 16.0
_PROBE_MAX_HITS = 16

# 采样跟随平滑参数（避免 20Hz 物理/网络步进抖动与过冲回弹）
_SEG_DEFAULT = 0.05
_SEG_MIN = 0.035
_SEG_MAX = 0.2
_SEG_SMOOTH = 0.3
_SEG_STRETCH = 1.15
_CONVERGE_RATE = 14.0

# 玩家站立随动与竖直贴地防抖参数
_GROUND_FRICTION = 0.546
_AIR_FRICTION = 0.91
_GRAVITY = 0.08
_AIR_DRAG = 0.98
_JUMP_VY = 0.34
_JUMP_MARGIN = 0.12
_GLUE_CATCH = 0.18
_GLUE_HOLD = 0.6
_GLUE_SINK = 0.005
_ASCENT_PUSH = 0.08
_LIFT_EXTRA = 0.1
_RISE_SLACK = 1.5
_DROP_EXTRA = 0.35
_STAND_GAP = 0.35
_AIR_REACH = 4.5
_AIR_TICKS = 40
_FOOT_HALF = 0.25
_GLITCH_STEP_SQ = 16.0

_render_states = {}  # type: dict[str, dict]
_geo_counter = [0]
_rider_state = {
    "entity": None,
    "prev": (0.0, 0.0),
    "air_ticks": 0,
    "airborne": False,
    "glued": False,
    "lift": 0.0,
}


class _SampleFollower(object):
    __slots__ = ("_start", "_end", "_t0", "_duration", "_last_arrival")

    def __init__(self, value, now):
        self._start = self._end = float(value)
        self._t0 = self._last_arrival = now
        self._duration = _SEG_DEFAULT

    def push(self, value, now):
        value = float(value)
        if abs(value - self._end) <= 1e-6:
            return
        shown = self.value(now)
        gap = now - self._last_arrival
        if _SEG_MIN <= gap <= _SEG_MAX:
            self._duration += (gap - self._duration) * _SEG_SMOOTH
        self._start = shown
        self._end = value
        self._t0 = now
        self._last_arrival = now

    def value(self, now):
        alpha = (now - self._t0) / (self._duration * _SEG_STRETCH)
        if alpha >= 1.0:
            return self._end
        return self._start + (self._end - self._start) * max(0.0, alpha)


def _next_geo_name(entity_id):
    _geo_counter[0] += 1
    return "st_magnet_geo_%s_%d" % (entity_id, _geo_counter[0])


def _world_pos(state, offset):
    spawn = state["spawn_pos"]
    sdir = state["slide_dir"]
    delta = float(offset) - float(state["start_offset"])
    return (
        spawn[0] + sdir[0] * delta,
        spawn[1] + sdir[1] * delta,
        spawn[2] + sdir[2] * delta,
    )


def _sample_physx_offset(entity_id, state):
    """直接读取客户端 PhysX 刚体当前帧精确位置，确保画面与碰撞箱零相位差。"""
    probe = state.get("physx_probe")
    spawn = state["spawn_pos"]
    sdir = state["slide_dir"]
    start_off = state["start_offset"]
    if probe:
        axis = 0 if sdir[0] else (1 if sdir[1] else 2)
        sign = float(sdir[axis])
        guess_delta = state["render_offset"] - start_off
        shift = guess_delta - _PROBE_MARGIN
        origin = (
            spawn[0] + probe[0] + sdir[0] * shift,
            spawn[1] + probe[1] + sdir[1] * shift,
            spawn[2] + probe[2] + sdir[2] * shift,
        )
        physx = CF.CreatePhysx(LEVEL_ID)
        if physx:
            hits = physx.Raycast(origin, (float(sdir[0]), float(sdir[1]), float(sdir[2])), 2.0 * _PROBE_MARGIN, _PROBE_MAX_HITS) or ()
            for hit in hits:
                if hit.get("entityId") == entity_id:
                    hit_pos = hit.get("pos")
                    if hit_pos is not None:
                        state["physx_hit"] = True
                        return start_off + (float(hit_pos[axis]) - spawn[axis] - probe[axis]) * sign

    if not state.get("physx_hit"):
        pos_comp = CF.CreatePos(entity_id)
        p = pos_comp.GetPos() if pos_comp else None
        if p:
            return start_off + (
                (p[0] - spawn[0]) * sdir[0]
                + (p[1] - spawn[1]) * sdir[1]
                + (p[2] - spawn[2]) * sdir[2]
            )
    return None


def _dispose(entity_id):
    state = _render_states.pop(entity_id, None)
    if _rider_state["entity"] == entity_id:
        _rider_state["entity"] = None
    if not state:
        return
    proxy_id = state.get("proxy_id")
    geo_name = state.get("geo_name")
    if proxy_id and geo_name:
        render = CF.CreateActorRender(proxy_id)
        if render:
            render.DeleteActorBlockGeometry(geo_name)
    if proxy_id:
        GetClient().DestroyClientEntity(proxy_id)


def _clear_all():
    for eid in list(_render_states.keys()):
        _dispose(eid)
    _rider_state["entity"] = None
    _rider_state["prev"] = (0.0, 0.0)
    _rider_state["glued"] = False
    _rider_state["lift"] = 0.0


def _attach_geometry(entity_id, proxy_id, geo_name, bbox_offset, retry=0):
    state = _render_states.get(entity_id)
    if state is None or state.get("proxy_id") != proxy_id or state.get("geo_name") != geo_name:
        return
    render = CF.CreateActorRender(proxy_id)
    if render and render.AddActorBlockGeometry(geo_name, bbox_offset, (180.0, 0.0, 180.0), True):
        state["attached"] = True
        return
    if retry < _ATTACH_MAX_RETRIES:
        ExecLater(0.1, _attach_geometry, entity_id, proxy_id, geo_name, bbox_offset, retry + 1)


@MagnetStructureSync.Listen()
def _on_structure_sync(event):
    # type: (MagnetStructureSync) -> None
    eid = event.entity_id
    if not eid or not event.palette_data:
        return
    _dispose(eid)

    block_comp = CF.CreateBlock(LEVEL_ID)
    palette = block_comp.GetBlankBlockPalette() if block_comp else None
    if not palette or not palette.DeserializeBlockPalette(event.palette_data):
        return

    geo_name = _next_geo_name(eid)
    block_geo = CF.CreateBlockGeometry(LEVEL_ID)
    final_geo = block_geo.CombineBlockPaletteToGeometry(palette, geo_name) if block_geo else None
    if not final_geo:
        return

    now = _clock()
    state = {
        "entity_id": eid,
        "lifecycle_id": event.lifecycle_id,
        "dim": event.dim,
        "spawn_pos": tuple(float(v) for v in event.spawn_pos),
        "slide_dir": tuple(int(v) for v in event.slide_dir),
        "bbox_offset": tuple(float(v) for v in event.bbox_offset),
        "physx_probe": tuple(float(v) for v in event.physx_probe) if event.physx_probe else None,
        "physx_hit": False,
        "follower": None,
        "start_offset": float(event.start_offset),
        "render_offset": float(event.offset),
        "server_offset": float(event.offset),
        "physx_prev_offset": float(event.offset),
        "vel_per_sec": float(event.velocity) * TICKS_PER_SECOND,
        "sync_time": now,
        "last_frame_time": now,
        "geo_name": final_geo,
        "proxy_id": None,
        "attached": False,
    }

    init_pos = _world_pos(state, state["render_offset"])
    proxy_id = GetClient().CreateClientEntityByTypeStr(
        MAGNET_STRUCTURE_ENTITY,
        init_pos,
        (0.0, 0.0),
    )
    if not proxy_id:
        return
    CF.CreateModel(proxy_id).SetEntityShadowShow(False)
    state["proxy_id"] = proxy_id
    _render_states[eid] = state
    _attach_geometry(eid, proxy_id, final_geo, state["bbox_offset"], 0)


@MagnetStructurePose.Listen()
def _on_structure_pose(event):
    # type: (MagnetStructurePose) -> None
    state = _render_states.get(event.entity_id)
    if state is None:
        return
    if event.lifecycle_id and state.get("lifecycle_id") != event.lifecycle_id:
        return
    now = _clock()
    state["server_offset"] = float(event.offset)
    state["vel_per_sec"] = float(event.velocity) * TICKS_PER_SECOND
    state["sync_time"] = now
    if abs(state["vel_per_sec"]) < 1e-4 and abs(state["server_offset"] - state["render_offset"]) > 0.5:
        state["render_offset"] = state["server_offset"]
        state["follower"] = None


@MagnetStructureDestroy.Listen()
def _on_structure_destroy(event):
    # type: (MagnetStructureDestroy) -> None
    _dispose(event.entity_id)


@GameRenderTickEvent.Listen()
def _on_render_tick(event):
    if not _render_states:
        return
    now = _clock()
    for eid, state in list(_render_states.items()):
        proxy_id = state.get("proxy_id")
        if not proxy_id:
            continue
        dt = now - state["last_frame_time"]
        state["last_frame_time"] = now
        if dt <= 0.0 or dt > 0.25:
            dt = 0.016

        sample = _sample_physx_offset(eid, state)
        if sample is not None:
            follower = state["follower"]
            if follower is None:
                follower = state["follower"] = _SampleFollower(sample, now)
            else:
                follower.push(sample, now)
            cur = follower.value(now)
        else:
            vel = state["vel_per_sec"]
            elapsed = min(0.12, max(0.0, now - state["sync_time"]))
            predicted = state["server_offset"] + vel * elapsed
            cur = state["render_offset"]
            diff = predicted - cur
            if abs(diff) > 1.5:
                cur = predicted
            elif abs(diff) > 1e-5 or abs(vel) > 1e-5:
                cur = cur + diff * min(1.0, _CONVERGE_RATE * dt)

        state["render_offset"] = cur
        CF.CreatePos(proxy_id).SetPosForClientEntity(_world_pos(state, cur))


def _foot_probes(foot):
    x, z = float(foot[0]), float(foot[2])
    h = _FOOT_HALF
    return ((x, z), (x - h, z - h), (x + h, z - h), (x - h, z + h), (x + h, z + h))


def _platform_under(foot, standing):
    physx = CF.CreatePhysx(LEVEL_ID)
    if not physx:
        return None, None
    best_eid = None
    best_top = 0.0
    origin_y = float(foot[1]) + 0.4
    for x, z in _foot_probes(foot):
        hits = physx.Raycast((x, origin_y, z), (0.0, -1.0, 0.0), 0.4 + _AIR_REACH, 4) or ()
        for hit in hits:
            eid = hit.get("entityId")
            if eid in _render_states:
                top = float(hit["pos"][1])
                if best_eid is None or top > best_top:
                    best_eid = eid
                    best_top = top
                break
    if best_eid is None:
        return None, None
    gap = float(foot[1]) - best_top
    if standing:
        return (best_eid, best_top) if gap <= _STAND_GAP else (None, None)
    if best_eid == _rider_state["entity"] and _rider_state["air_ticks"] < _AIR_TICKS:
        return best_eid, best_top
    return None, None


def _stand_lift(foot_y, top_y, step_y, seen_y, last_lift, glued):
    # 原版起跳初速度约 0.42；提高阈值避免 PhysX 轻微顶脚误触发“起跳解除随动”
    residual = max(0.0, (float(last_lift) - _GRAVITY) * _AIR_DRAG)
    if float(seen_y) > max(_JUMP_VY, residual + _JUMP_MARGIN):
        return None
    reach = _GLUE_HOLD if glued else _GLUE_CATCH
    if float(foot_y) - float(top_y) > reach:
        return None
    rise = float(top_y) - float(foot_y)
    sy = float(step_y)
    if sy > 0.002:
        # 平台正在上升：消除 (0, 0.08] 死区，缓动起步和收尾也持续贴合上升
        if rise > sy * _RISE_SLACK + _ASCENT_PUSH + _LIFT_EXTRA:
            return None
        return max(sy * 0.5, min(rise, sy + _LIFT_EXTRA))
    if sy < -0.002:
        # 平台正在下降：温和贴地防腾空弹跳，减小压入深度
        return max(rise - _GLUE_SINK, sy - _DROP_EXTRA)
    if rise > _ASCENT_PUSH:
        if rise > _ASCENT_PUSH + _LIFT_EXTRA:
            return None
        return min(rise, _LIFT_EXTRA)
    return None


@PhysXPostSimulateClientEvent.Listen()
def _on_physx_post_simulate(event):
    if not _render_states and _rider_state["entity"] is None and not any(_rider_state["prev"]):
        return

    # 统一在每个 PhysX 步进更新所有活动结构的单步位移，消除首帧盲区
    step_by_eid = {}
    for eid, state in list(_render_states.items()):
        cur_off = _sample_physx_offset(eid, state)
        if cur_off is None:
            cur_off = state["server_offset"]
        prev_off = state.get("physx_prev_offset")
        state["physx_prev_offset"] = cur_off
        if prev_off is not None:
            delta = cur_off - prev_off
            sdir = state["slide_dir"]
            cand = (sdir[0] * delta, sdir[1] * delta, sdir[2] * delta)
            if cand[0] * cand[0] + cand[1] * cand[1] + cand[2] * cand[2] <= _GLITCH_STEP_SQ:
                step_by_eid[eid] = cand

    player_id = GetLocalPlayerId()
    if not player_id:
        return
    pos_comp = CF.CreatePos(player_id)
    motion_comp = CF.CreateActorMotion(player_id)
    attr_comp = CF.CreateAttr(player_id)
    player_comp = CF.CreatePlayer(player_id)
    foot = pos_comp.GetFootPos() if pos_comp else None
    if not foot or not motion_comp or not attr_comp:
        return

    grounded = bool(attr_comp.isEntityOnGround())
    airborne = _rider_state["airborne"]
    _rider_state["airborne"] = not grounded
    standing = grounded or _rider_state["glued"]
    riding = bool(player_comp.isRiding()) if player_comp else False

    eid, top = (None, None) if riding else _platform_under(foot, standing)
    _rider_state["entity"] = eid
    step = step_by_eid.get(eid) if eid is not None else None

    _rider_state["air_ticks"] = 0 if standing else _rider_state["air_ticks"] + 1
    if step is None:
        eid, step, top = None, (0.0, 0.0, 0.0), None

    if top is not None:
        top += step[1]

    seen = motion_comp.GetMotion() or (0.0, 0.0, 0.0)
    lift = None
    if eid is not None and top is not None:
        lift = _stand_lift(foot[1], top, step[1], seen[1], _rider_state["lift"], _rider_state["glued"])
    _rider_state["glued"] = lift is not None
    _rider_state["lift"] = lift or 0.0

    prev_x, prev_z = _rider_state["prev"]
    if not (step[0] or step[2] or prev_x or prev_z or lift is not None):
        return

    friction = _AIR_FRICTION if airborne else _GROUND_FRICTION
    mx = seen[0] - friction * prev_x + step[0]
    mz = seen[2] - friction * prev_z + step[2]
    my = lift if lift is not None else seen[1]
    motion_comp.SetMotion((mx, my, mz))
    _rider_state["prev"] = (step[0], step[2])

    MagnetRiderCarry(
        eid or "",
        mx,
        my,
        mz,
        step[0],
        step[2],
        airborne,
        lift is not None,
    ).send()


@OnLocalPlayerStopLoading.Listen()
def _on_player_ready(event):
    MagnetStructureRequestSync().send()


@DimensionChangeClientEvent.Listen()
def _on_dimension_change(event):
    _clear_all()
    ExecLater(0.25, lambda: MagnetStructureRequestSync().send())


@ClientUninitCallback()
def _on_client_uninit():
    _clear_all()
