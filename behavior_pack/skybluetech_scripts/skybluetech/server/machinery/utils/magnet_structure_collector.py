# coding=utf-8
from collections import deque

from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

from ....common.define.facing import FACING_DXYZ, OPPOSITE_FACING
from ....common.define.id_enum import Machinery
from ....common.define.id_enum.blocks import (
    IRON_SUPPORTER,
    MAGNET_NORTH,
    MAGNET_SOUTH,
)
from ....common.machinery_def.electromagnet import (
    DIAMOND_BLOCK,
    IRON_BLOCK,
    MAX_BLOCKS,
)

AXIS_CONNECTORS = frozenset((IRON_BLOCK, IRON_SUPPORTER))
POLE_BLOCKS = frozenset((MAGNET_NORTH, MAGNET_SOUTH))
AXIS_BLOCKS = AXIS_CONNECTORS | POLE_BLOCKS

_NAME_TO_DIR = {
    "down": 0,
    "up": 1,
    "north": 2,
    "south": 3,
    "west": 4,
    "east": 5,
}
_LEGACY_HORIZONTAL = (3, 4, 2, 5)  # south, west, north, east

_NON_SOLID_SKIP = frozenset((
    "",
    "minecraft:air",
    "minecraft:water",
    "minecraft:flowing_water",
    "minecraft:lava",
    "minecraft:flowing_lava",
    "minecraft:fire",
    "minecraft:soul_fire",
    "minecraft:structure_void",
    "minecraft:bubble_column",
    "minecraft:portal",
    "minecraft:end_portal",
    "minecraft:end_gateway",
)) | frozenset("minecraft:light_block_%d" % i for i in range(16))

_UNMOVABLE_BLACKLIST = frozenset((
    Machinery.ELECTROMAGNET,
    "minecraft:bedrock",
    "minecraft:barrier",
    "minecraft:command_block",
    "minecraft:chain_command_block",
    "minecraft:repeating_command_block",
    "minecraft:structure_block",
    "minecraft:jigsaw",
    "minecraft:mob_spawner",
    "minecraft:trial_spawner",
    "minecraft:vault",
    "minecraft:end_portal_frame",
    "minecraft:end_portal",
    "minecraft:end_gateway",
    "minecraft:portal",
    "minecraft:lodestone",
    "minecraft:moving_block",
    "minecraft:piston_arm_collision",
    "minecraft:sticky_piston_arm_collision",
    "minecraft:obsidian",
    "minecraft:crying_obsidian",
    "minecraft:respawn_anchor",
    "minecraft:reinforced_deepslate",
))

_TORCHES = frozenset((
    "minecraft:torch",
    "minecraft:soul_torch",
    "minecraft:copper_torch",
    "minecraft:redstone_torch",
    "minecraft:unlit_redstone_torch",
    "minecraft:underwater_torch",
))
_LANTERNS = frozenset((
    "minecraft:lantern",
    "minecraft:soul_lantern",
    "minecraft:copper_lantern",
    "minecraft:exposed_copper_lantern",
    "minecraft:weathered_copper_lantern",
    "minecraft:oxidized_copper_lantern",
    "minecraft:waxed_copper_lantern",
    "minecraft:waxed_exposed_copper_lantern",
    "minecraft:waxed_weathered_copper_lantern",
    "minecraft:waxed_oxidized_copper_lantern",
))
_RAILS = frozenset((
    "minecraft:rail",
    "minecraft:golden_rail",
    "minecraft:detector_rail",
    "minecraft:activator_rail",
))
_DIODES = frozenset((
    "minecraft:unpowered_repeater",
    "minecraft:powered_repeater",
    "minecraft:unpowered_comparator",
    "minecraft:powered_comparator",
))
_FLOOR_BRITTLE = frozenset((
    "minecraft:redstone_wire",
    "minecraft:flower_pot",
    "minecraft:moss_carpet",
    "minecraft:cake",
    "minecraft:standing_banner",
    "minecraft:snow_layer",
    "minecraft:carpet",
))

_destroy_time_cache = {}
_max_hardness_cache = [None]


def _get_destroy_time(block_name):
    if not block_name or block_name == "minecraft:air":
        return 0.0
    if block_name in _destroy_time_cache:
        return _destroy_time_cache[block_name]
    info = CF.CreateBlockInfo(LEVEL_ID).GetBlockBasicInfo(block_name)
    if not info or "destroyTime" not in info or info["destroyTime"] is None:
        _destroy_time_cache[block_name] = None
        return None
    val = float(info["destroyTime"])
    _destroy_time_cache[block_name] = val
    return val


def get_max_movable_hardness():
    if _max_hardness_cache[0] is not None:
        return _max_hardness_cache[0]
    iron_dt = _get_destroy_time(IRON_BLOCK)
    diamond_dt = _get_destroy_time(DIAMOND_BLOCK)
    candidates = [v for v in (iron_dt, diamond_dt) if v is not None and v >= 0.0]
    limit = max(candidates) if candidates else 5.0
    _max_hardness_cache[0] = limit
    return limit


def is_brittle_block(name):
    if not name:
        return False
    if (
        name in _TORCHES
        or name in _LANTERNS
        or name in _RAILS
        or name in _DIODES
        or name in _FLOOR_BRITTLE
        or name in ("minecraft:ladder", "minecraft:lever", "minecraft:bell", "minecraft:wall_banner")
    ):
        return True
    if name.startswith("minecraft:"):
        if (
            name.endswith("_button")
            or name.endswith("_pressure_plate")
            or name.endswith("_carpet")
            or name.endswith("_sign")
            or name.endswith("_door")
        ):
            return True
    return False


def _facing_from_state(states, key):
    val = (states or {}).get(key)
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val if 0 <= val <= 5 else None
    return _NAME_TO_DIR.get(val)


def get_brittle_support_directions(name, states):
    """返回该脆弱方块依赖的支撑面方向列表（指向支撑方块的方向索引 0..5）。"""
    states = states or {}
    if name in _TORCHES:
        tf = states.get("torch_facing_direction")
        if tf == "top":
            return (0,)
        # Bedrock torch_facing_direction='west' 表示火把贴在东侧墙上（火把朝西伸出）
        d = _NAME_TO_DIR.get(tf)
        if d is not None and d >= 2:
            return (d,)
        return (0,)
    if name == "minecraft:ladder" or name.endswith("_wall_sign") or name == "minecraft:wall_banner":
        f = _facing_from_state(states, "facing_direction")
        if f is None:
            f = _facing_from_state(states, "minecraft:facing_direction")
        if f is not None:
            return (OPPOSITE_FACING[f],)
        return ()
    if name.endswith("_button"):
        f = _facing_from_state(states, "facing_direction")
        if f is None:
            f = _facing_from_state(states, "minecraft:facing_direction")
        if f is not None:
            return (OPPOSITE_FACING[f],)
        return ()
    if name == "minecraft:lever":
        ld = states.get("lever_direction") or ""
        if ld.startswith("up_"):
            return (0,)
        if ld.startswith("down_"):
            return (1,)
        d = _NAME_TO_DIR.get(ld)
        if d is not None:
            return (OPPOSITE_FACING[d],)
        return (0,)
    if name in _LANTERNS:
        return (1,) if states.get("hanging") else (0,)
    if name == "minecraft:bell":
        att = states.get("attachment")
        if att == "standing":
            return (0,)
        if att == "hanging":
            return (1,)
        raw_dir = states.get("direction")
        if isinstance(raw_dir, int) and 0 <= raw_dir <= 3:
            return (OPPOSITE_FACING[_LEGACY_HORIZONTAL[raw_dir]],)
        return (0,)
    if name.endswith("_door"):
        if states.get("upper_block_bit"):
            return (0,)
        return (0, 1)
    if (
        name in _RAILS
        or name in _DIODES
        or name in _FLOOR_BRITTLE
        or name.endswith("_pressure_plate")
        or name.endswith("_carpet")
        or name.endswith("_sign")
    ):
        return (0,)
    return ()


def is_movable_block(name, pos, excluded_positions):
    if not name or name in _NON_SOLID_SKIP or name in _UNMOVABLE_BLACKLIST:
        return False
    if pos in excluded_positions:
        return False
    if name.startswith("skybluetech:flowing_"):
        return False
    dt = _get_destroy_time(name)
    if dt is not None:
        if dt < 0.0 or dt > get_max_movable_hardness():
            return False
    return True


def _get_block_name(block_info, dim, pos, cache):
    if pos in cache:
        return cache[pos]
    data = block_info.GetBlockNew(pos, dim)
    name = data.get("name", "") if data else ""
    cache[pos] = name
    return name


def _scan_line(block_info, dim, start_pos, unit_vec, em_pos, name_cache):
    """沿 unit_vec 正反双向扫描连续的 {iron_block, magnet_north, magnet_south} 直线。"""
    line_positions = [start_pos]
    for sign in (-1, 1):
        dx, dy, dz = unit_vec[0] * sign, unit_vec[1] * sign, unit_vec[2] * sign
        for step in range(1, MAX_BLOCKS):
            p = (start_pos[0] + dx * step, start_pos[1] + dy * step, start_pos[2] + dz * step)
            if p == em_pos:
                break
            bname = _get_block_name(block_info, dim, p, name_cache)
            if bname not in AXIS_BLOCKS:
                break
            line_positions.append(p)
    return line_positions


def detect_magnetic_axis(dim, em_pos, facing_dxyz):
    """
    从电磁铁正面邻格检测有效磁力主轴。

    返回 dict 或 None:
      {
        "front_pos": tuple[int, int, int],
        "s_pos": tuple[int, int, int],
        "n_pos": tuple[int, int, int],
        "slide_dir": tuple[int, int, int],  # offset 从 0(S) -> L(N) 时结构的移动方向
        "stroke_length": int,
        "current_offset": int,              # 当前时刻结构相对 S 端对齐点的位移
        "axis_positions": list[tuple[int, int, int]],
      }
    """
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    name_cache = {}
    front_pos = (
        em_pos[0] + facing_dxyz[0],
        em_pos[1] + facing_dxyz[1],
        em_pos[2] + facing_dxyz[2],
    )
    front_name = _get_block_name(block_info, dim, front_pos, name_cache)
    if front_name not in AXIS_BLOCKS:
        return None

    # 磁条与电磁铁 front 面垂直，沿另外两条正交坐标轴寻找直连的南北磁极
    facing_axis = 0 if facing_dxyz[0] else (1 if facing_dxyz[1] else 2)
    candidate_axes = []
    for axis_idx in (0, 1, 2):
        if axis_idx == facing_axis:
            continue
        unit = (1, 0, 0) if axis_idx == 0 else ((0, 1, 0) if axis_idx == 1 else (0, 0, 1))
        line_positions = _scan_line(block_info, dim, front_pos, unit, em_pos, name_cache)
        south_list = []
        north_list = []
        for p in line_positions:
            bn = _get_block_name(block_info, dim, p, name_cache)
            if bn == MAGNET_SOUTH:
                south_list.append(p)
            elif bn == MAGNET_NORTH:
                north_list.append(p)
        if not south_list or not north_list:
            continue

        # 有多个磁极端时选离电磁铁正面最近的
        def dist_to_front(p):
            return abs(p[0] - front_pos[0]) + abs(p[1] - front_pos[1]) + abs(p[2] - front_pos[2])

        s_pos = min(south_list, key=dist_to_front)
        n_pos = min(north_list, key=dist_to_front)
        diff = (s_pos[0] - n_pos[0], s_pos[1] - n_pos[1], s_pos[2] - n_pos[2])
        stroke = abs(diff[0]) + abs(diff[1]) + abs(diff[2])
        if stroke < 2:
            continue
        slide_dir = (diff[0] // stroke, diff[1] // stroke, diff[2] // stroke)

        # 确认两极之间至少存在铁块或铁支架连接
        has_connector = False
        for step in range(1, stroke):
            mid = (
                n_pos[0] + slide_dir[0] * step,
                n_pos[1] + slide_dir[1] * step,
                n_pos[2] + slide_dir[2] * step,
            )
            if _get_block_name(block_info, dim, mid, name_cache) in AXIS_CONNECTORS:
                has_connector = True
                break
        if not has_connector:
            continue

        # current_offset = dot(s_pos - front_pos, slide_dir)
        # S 在 front_pos 时为 0；N 在 front_pos 时为 stroke
        current_offset = (
            (s_pos[0] - front_pos[0]) * slide_dir[0]
            + (s_pos[1] - front_pos[1]) * slide_dir[1]
            + (s_pos[2] - front_pos[2]) * slide_dir[2]
        )
        score = (min(dist_to_front(s_pos), dist_to_front(n_pos)), stroke)
        candidate_axes.append((score, {
            "front_pos": front_pos,
            "s_pos": s_pos,
            "n_pos": n_pos,
            "slide_dir": slide_dir,
            "stroke_length": stroke,
            "current_offset": current_offset,
            "axis_positions": line_positions,
        }))

    if not candidate_axes:
        return None
    candidate_axes.sort(key=lambda item: item[0])
    return candidate_axes[0][1]


def collect_magnetic_structure(dim, em_pos, facing_dxyz, excluded_positions=None):
    """
    收集电磁铁驱动的完整方块集合：
      1. 磁力主轴（直连铁块 + 南北磁极）
      2. 与主轴连通的铁支架方块（iron_supporter）
      3. 紧贴铁支架的非主轴/非支架可移动方块作为种子，按同 block_name BFS 延伸
      4. 附着在已纳入方块表面的脆弱方块（火把/按钮/拉杆/告示牌/红石线等）

    返回 (result_dict, error_code):
      error_code 为 None 表示成功，否则为 "no_axis" / "too_many_blocks"
    """
    axis_info = detect_magnetic_axis(dim, em_pos, facing_dxyz)
    if axis_info is None:
        return None, "no_axis"

    block_info = CF.CreateBlockInfo(LEVEL_ID)
    block_state = CF.CreateBlockState(LEVEL_ID)
    name_cache = {}
    excluded = set(excluded_positions or ())
    excluded.add(em_pos)

    collected = set()
    ordered = []

    def try_add(pos):
        if pos in collected:
            return True
        if len(ordered) >= MAX_BLOCKS:
            return False
        collected.add(pos)
        ordered.append(pos)
        return True

    # 阶段 1：主磁轴（若主轴中本身含铁支架，也一并纳入阶段 2 骨架种子）
    supporters = []
    supporter_queue = deque()
    for pos in axis_info["axis_positions"]:
        bname = _get_block_name(block_info, dim, pos, name_cache)
        if is_movable_block(bname, pos, excluded):
            if not try_add(pos):
                return None, "too_many_blocks"
            if bname == IRON_SUPPORTER:
                supporters.append(pos)
                supporter_queue.append(pos)

    # 阶段 2：铁支架骨架 BFS（从主磁轴 6 邻接出发）
    for pos in list(ordered):
        for dx, dy, dz in FACING_DXYZ:
            npos = (pos[0] + dx, pos[1] + dy, pos[2] + dz)
            if npos in collected or npos in excluded:
                continue
            if _get_block_name(block_info, dim, npos, name_cache) == IRON_SUPPORTER:
                if not try_add(npos):
                    return None, "too_many_blocks"
                supporters.append(npos)
                supporter_queue.append(npos)

    while supporter_queue:
        cur = supporter_queue.popleft()
        for dx, dy, dz in FACING_DXYZ:
            npos = (cur[0] + dx, cur[1] + dy, cur[2] + dz)
            if npos in collected or npos in excluded:
                continue
            if _get_block_name(block_info, dim, npos, name_cache) == IRON_SUPPORTER:
                if not try_add(npos):
                    return None, "too_many_blocks"
                supporters.append(npos)
                supporter_queue.append(npos)

    # 阶段 3：紧贴铁支架的种子方块按同 block_name BFS 延伸
    for sp in supporters:
        for dx, dy, dz in FACING_DXYZ:
            seed = (sp[0] + dx, sp[1] + dy, sp[2] + dz)
            if seed in collected or seed in excluded:
                continue
            seed_name = _get_block_name(block_info, dim, seed, name_cache)
            if seed_name == IRON_SUPPORTER or is_brittle_block(seed_name):
                continue
            if not is_movable_block(seed_name, seed, excluded):
                continue
            if not try_add(seed):
                return None, "too_many_blocks"
            same_queue = deque([seed])
            while same_queue:
                cur = same_queue.popleft()
                for ndx, ndy, ndz in FACING_DXYZ:
                    npos = (cur[0] + ndx, cur[1] + ndy, cur[2] + ndz)
                    if npos in collected or npos in excluded:
                        continue
                    nname = _get_block_name(block_info, dim, npos, name_cache)
                    if nname != seed_name:
                        continue
                    if not is_movable_block(nname, npos, excluded):
                        continue
                    if not try_add(npos):
                        return None, "too_many_blocks"
                    same_queue.append(npos)

    # 阶段 4：附着在已纳入方块表面的脆弱方块（如火把、拉杆、按钮、红石线、门上下半）
    brittle_scan = deque(ordered)
    while brittle_scan:
        cur = brittle_scan.popleft()
        for dir_idx, (dx, dy, dz) in enumerate(FACING_DXYZ):
            npos = (cur[0] + dx, cur[1] + dy, cur[2] + dz)
            if npos in collected or npos in excluded:
                continue
            nname = _get_block_name(block_info, dim, npos, name_cache)
            if not is_brittle_block(nname) or not is_movable_block(nname, npos, excluded):
                continue
            nstates = block_state.GetBlockStates(npos, dim) or {}
            support_dirs = get_brittle_support_directions(nname, nstates)
            if OPPOSITE_FACING[dir_idx] in support_dirs:
                if not try_add(npos):
                    return None, "too_many_blocks"
                brittle_scan.append(npos)

    axis_info["positions"] = ordered
    return axis_info, None
