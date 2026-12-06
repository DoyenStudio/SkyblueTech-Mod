# coding=utf-8
import copy

from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.utils.timer import ExecLater

from ..core import pool, slow_ticking
from ..core.registry import TryGetMachineCls
from ...transmitters.base.logic import LogicModule
from .magnet_structure_collector import is_brittle_block


def _all_transmitter_logics():
    seen = set()
    out = []
    from ...transmitters.wire import logic as wire_logic
    from ...transmitters.fluid_pipe import logic as fluid_logic
    from ...transmitters.item_pipe import logic as item_logic

    for mod in (wire_logic, fluid_logic, item_logic):
        lm = getattr(mod, "logic_module", None)
        if lm is not None and id(lm) not in seen:
            seen.add(id(lm))
            out.append(lm)
    for lm in LogicModule._instances.values():
        if id(lm) not in seen:
            seen.add(id(lm))
            out.append(lm)
    return out

_VANILLA_BE_SKIP_KEYS = frozenset((
    "x",
    "y",
    "z",
    "id",
    "Items",
    "isMovable",
    "exData",
))

_REPLACEABLE_BLOCKS = frozenset((
    "",
    "minecraft:air",
    "minecraft:water",
    "minecraft:flowing_water",
    "minecraft:lava",
    "minecraft:flowing_lava",
    "minecraft:tallgrass",
    "minecraft:short_grass",
    "minecraft:double_plant",
    "minecraft:snow_layer",
    "minecraft:vine",
    "minecraft:fire",
    "minecraft:soul_fire",
    "minecraft:structure_void",
    "minecraft:deadbush",
    "minecraft:fern",
    "minecraft:seagrass",
))


def is_replaceable_block(name):
    if not name or name in _REPLACEABLE_BLOCKS:
        return True
    if name.startswith("minecraft:light_block_"):
        return True
    return False


def _has_block_collision(block_info, dim, pos, name):
    if is_replaceable_block(name) or is_brittle_block(name):
        return False
    col = block_info.GetBlockCollision(pos, dim)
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


def _capture_container_slots(item_comp, dim, pos):
    size = item_comp.GetContainerSize(pos, dim)
    if not size or size <= 0:
        return None
    slots = []
    for slot in range(int(size)):
        item = item_comp.GetContainerItem(pos, slot, dim, True)
        if item and item.get("newItemName") and item.get("count", 0) > 0:
            slots.append((slot, copy.deepcopy(item)))
    return slots


def _clear_container_slots(item_comp, dim, pos, slots):
    if not slots:
        return
    for slot, _ in slots:
        item_comp.SpawnItemToContainer({}, slot, pos, dim)


def _capture_block_entity(block_info, dim, pos, name):
    nbt = block_info.GetBlockEntityData(dim, pos)
    if not isinstance(nbt, dict) or not nbt:
        return None, None
    ex_data = None
    vanilla_nbt = None
    if not name.startswith("minecraft:"):
        raw_ex = nbt.get("exData")
        if isinstance(raw_ex, dict) and raw_ex:
            ex_data = copy.deepcopy(raw_ex)
    else:
        picked = {}
        for k, v in nbt.items():
            if k in _VANILLA_BE_SKIP_KEYS:
                continue
            picked[k] = copy.deepcopy(v)
        if picked:
            vanilla_nbt = picked
    return ex_data, vanilla_nbt


def build_merged_aabbs(rel_positions):
    """将相邻实心相对坐标贪心合并为尽量少的 3D 盒体列表 [(min_xyz, max_xyz), ...]。"""
    remaining = set(rel_positions)
    boxes = []
    while remaining:
        sx, sy, sz = min(remaining)
        ex = sx
        while (ex + 1, sy, sz) in remaining:
            ex += 1
        ey = sy
        while all((x, ey + 1, sz) in remaining for x in range(sx, ex + 1)):
            ey += 1
        ez = sz
        while all(
            (x, y, ez + 1) in remaining
            for x in range(sx, ex + 1)
            for y in range(sy, ey + 1)
        ):
            ez += 1
        for x in range(sx, ex + 1):
            for y in range(sy, ey + 1):
                for z in range(sz, ez + 1):
                    remaining.discard((x, y, z))
        boxes.append(([sx, sy, sz], [ex, ey, ez]))
    return boxes


def compute_leading_cells(solid_rels, direction):
    """计算沿 direction 方向最前端暴露在外的实心相对坐标集合。"""
    solid_set = set(tuple(p) for p in solid_rels)
    dx, dy, dz = direction
    return [
        [p[0], p[1], p[2]]
        for p in solid_set
        if (p[0] + dx, p[1] + dy, p[2] + dz) not in solid_set
    ]


def capture_and_clear_structure(dim, positions, anchor_pos, slide_dir):
    """
    打包结构调色板、方块状态、容器物品、方块实体与机器数据，并干净清空原世界方块。
    """
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    block_state = CF.CreateBlockState(LEVEL_ID)
    block_comp = CF.CreateBlock(LEVEL_ID)
    item_comp = CF.CreateItem(LEVEL_ID)

    pos_list = [tuple(p) for p in positions]
    palette = block_comp.GetBlockPaletteFromPosList(dim, pos_list)
    palette_data = palette.SerializeBlockPalette() if palette else None

    spawn_pos = (anchor_pos[0] + 0.5, float(anchor_pos[1]), anchor_pos[2] + 0.5)
    min_x = min(p[0] for p in pos_list)
    min_y = min(p[1] for p in pos_list)
    min_z = min(p[2] for p in pos_list)
    bbox_offset = (
        min_x - spawn_pos[0] + 0.5,
        min_y - spawn_pos[1],
        min_z - spawn_pos[2] + 0.5,
    )

    snapshots = []
    solid_rels = []
    containers_to_clear = []

    for pos in pos_list:
        info = block_info.GetBlockNew(pos, dim) or {}
        name = info.get("name", "")
        if not name or name == "minecraft:air":
            continue
        aux = int(info.get("aux", 0) or 0)
        states = block_state.GetBlockStates(pos, dim)
        brittle = is_brittle_block(name)
        has_col = _has_block_collision(block_info, dim, pos, name)

        # 若是本模组已加载机器，先 flush slow_ticking 再快照 bdata
        machine = pool.GetLoadedMachine(dim, pos[0], pos[1], pos[2])
        if machine is not None:
            slow_ticking.flush_safely(machine.handler)

        slots = _capture_container_slots(item_comp, dim, pos)
        ex_data, vanilla_nbt = _capture_block_entity(block_info, dim, pos, name)

        rel = (pos[0] - anchor_pos[0], pos[1] - anchor_pos[1], pos[2] - anchor_pos[2])
        if has_col:
            solid_rels.append(rel)
        if slots:
            containers_to_clear.append((pos, slots))

        snap = {
            "rel": [rel[0], rel[1], rel[2]],
            "name": name,
            "aux": aux,
            "brittle": brittle,
            "collision": has_col,
        }
        if isinstance(states, dict) and states:
            snap["states"] = dict(states)
        if slots:
            snap["slots"] = [[slot, item] for slot, item in slots]
        if ex_data:
            snap["ex_data"] = ex_data
        if vanilla_nbt:
            snap["vanilla_nbt"] = vanilla_nbt
        snapshots.append(snap)

    # 通知所有管线模块即将批量移除这批坐标，避免同网多节点同 tick 拆除误报空网错误
    for logic in _all_transmitter_logics():
        logic.mark_batch_removed(dim, pos_list)

    # 先干净卸载本模组机器实例（不触发 OnDestroy，避免弹出升级件/物品）
    for pos in pos_list:
        machine = pool.PopMachineStrict(dim, pos[0], pos[1], pos[2])
        if machine is not None:
            machine.handler.CallOnUnloadHandlers()

    # 清空容器槽位防止替换为空气时掉落物品
    for pos, slots in containers_to_clear:
        _clear_container_slots(item_comp, dim, pos, slots)

    # 先清脆弱方块再清实心方块，关闭邻居更新避免附着物误弹落
    air = {"name": "minecraft:air", "aux": 0}
    brittle_positions = []
    solid_positions = []
    for snap in snapshots:
        r = snap["rel"]
        wpos = (anchor_pos[0] + r[0], anchor_pos[1] + r[1], anchor_pos[2] + r[2])
        if snap["brittle"]:
            brittle_positions.append(wpos)
        else:
            solid_positions.append(wpos)

    for wpos in brittle_positions:
        block_info.SetBlockNew(wpos, air, 0, dim, False, False)
    for wpos in solid_positions:
        block_info.SetBlockNew(wpos, air, 0, dim, False, False)

    for wpos in pos_list:
        pool.InvalidateNearbyCaches(dim, wpos[0], wpos[1], wpos[2])

    aabbs = build_merged_aabbs(solid_rels)
    neg_dir = (-slide_dir[0], -slide_dir[1], -slide_dir[2])
    leading_pos = compute_leading_cells(solid_rels, slide_dir)
    leading_neg = compute_leading_cells(solid_rels, neg_dir)

    return {
        "snapshots": snapshots,
        "palette_data": palette_data,
        "spawn_pos": list(spawn_pos),
        "bbox_offset": list(bbox_offset),
        "aabbs": aabbs,
        "leading_pos": leading_pos,
        "leading_neg": leading_neg,
    }


def _drop_items(item_comp, dim, pos, slots):
    center = (pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5)
    for _, item in slots:
        item_comp.SpawnItemToLevel(copy.deepcopy(item), dim, center)


def _restore_ex_data_and_machine(dim, pos, block_name, ex_data, slots, retry=True):
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    item_comp = CF.CreateItem(LEVEL_ID)
    if ex_data:
        nbt = block_info.GetBlockEntityData(dim, pos)
        if not isinstance(nbt, dict):
            if retry:
                ExecLater(
                    0.05,
                    _restore_ex_data_and_machine,
                    dim,
                    pos,
                    block_name,
                    ex_data,
                    slots,
                    False,
                )
                return
        else:
            nbt = dict(nbt)
            nbt["exData"] = copy.deepcopy(ex_data)
            block_info.SetBlockEntityData(dim, pos, nbt)

    if slots:
        size = item_comp.GetContainerSize(pos, dim) or 0
        if size <= 0 and retry:
            ExecLater(
                0.05,
                _restore_ex_data_and_machine,
                dim,
                pos,
                block_name,
                None,
                slots,
                False,
            )
            return
        for slot, item in slots:
            if 0 <= slot < size:
                item_comp.SpawnItemToContainer(copy.deepcopy(item), slot, pos, dim)
            else:
                _drop_items(item_comp, dim, pos, [(slot, item)])

    machine_cls = TryGetMachineCls(block_name)
    if machine_cls is not None:
        pool.PopMachineStrict(dim, pos[0], pos[1], pos[2])
        try:
            pool.LoadMachine(dim, pos[0], pos[1], pos[2], machine_cls)
        except Exception:
            pass
        for logic in _all_transmitter_logics():
            logic.on_block_restored(dim, pos[0], pos[1], pos[2], block_name)
    pool.InvalidateNearbyCaches(dim, pos[0], pos[1], pos[2])


def _restore_vanilla_nbt(dim, pos, vanilla_nbt, retry=True):
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    nbt = block_info.GetBlockEntityData(dim, pos)
    if not isinstance(nbt, dict):
        if retry:
            ExecLater(0.05, _restore_vanilla_nbt, dim, pos, vanilla_nbt, False)
        return
    merged = dict(nbt)
    for k, v in vanilla_nbt.items():
        merged[k] = copy.deepcopy(v)
    block_info.SetBlockEntityData(dim, pos, merged)


def restore_structure(dim, anchor_pos, slide_dir, grid_delta, snapshots):
    """
    将快照按两遍（先实心后脆弱）落格还原到世界，并恢复容器、方块实体和本模组机器状态。
    """
    block_info = CF.CreateBlockInfo(LEVEL_ID)
    block_state = CF.CreateBlockState(LEVEL_ID)
    item_comp = CF.CreateItem(LEVEL_ID)

    shift = (
        slide_dir[0] * int(grid_delta),
        slide_dir[1] * int(grid_delta),
        slide_dir[2] * int(grid_delta),
    )

    solid_snaps = [s for s in snapshots if not s.get("brittle")]
    brittle_snaps = [s for s in snapshots if s.get("brittle")]
    placed_positions = []

    for group in (solid_snaps, brittle_snaps):
        for snap in group:
            rel = snap["rel"]
            wpos = (
                int(anchor_pos[0]) + int(rel[0]) + shift[0],
                int(anchor_pos[1]) + int(rel[1]) + shift[1],
                int(anchor_pos[2]) + int(rel[2]) + shift[2],
            )
            existing = block_info.GetBlockNew(wpos, dim) or {}
            existing_name = existing.get("name", "")
            if existing_name and not is_replaceable_block(existing_name):
                # 极端情况（如紧急落格时目标格已被实心方块占用）：安全掉落原容器物品与方块，避免吞掉或覆盖不可破坏方块
                if snap.get("slots"):
                    _drop_items(item_comp, dim, wpos, snap["slots"])
                item_comp.SpawnItemToLevel(
                    {"newItemName": snap["name"], "newAuxValue": int(snap.get("aux", 0)), "count": 1},
                    dim,
                    (wpos[0] + 0.5, wpos[1] + 0.5, wpos[2] + 0.5),
                )
                continue

            block_dict = {
                "name": snap["name"],
                "aux": int(snap.get("aux", 0)),
            }
            block_info.SetBlockNew(wpos, block_dict, 0, dim, False, False)
            if snap.get("states"):
                restored_states = {
                    k: v
                    for k, v in snap["states"].items()
                    if not k.startswith("skybluetech:connection_")
                }
                if restored_states:
                    cur_states = block_state.GetBlockStates(wpos, dim)
                    if isinstance(cur_states, dict):
                        cur_states.update(restored_states)
                        block_state.SetBlockStates(wpos, cur_states, dim)
                    else:
                        block_state.SetBlockStates(wpos, restored_states, dim)
            placed_positions.append((wpos, snap))

    for wpos, snap in placed_positions:
        bname = snap["name"]
        ex_data = snap.get("ex_data")
        vanilla_nbt = snap.get("vanilla_nbt")
        slots = snap.get("slots")
        if ex_data or slots or TryGetMachineCls(bname) is not None:
            _restore_ex_data_and_machine(dim, wpos, bname, ex_data, slots, retry=True)
        if vanilla_nbt:
            _restore_vanilla_nbt(dim, wpos, vanilla_nbt, retry=True)
        pool.InvalidateNearbyCaches(dim, wpos[0], wpos[1], wpos[2])

    # 自定义管线与机器会通过 ServerPlaceBlockEntityEvent 自动同步建网；
    # 此处为原版容器（不触发 ServerPlaceBlockEntityEvent）补充触发连接重建
    logics = _all_transmitter_logics()
    for wpos, snap in placed_positions:
        bname = snap["name"]
        if bname.startswith("minecraft:"):
            for logic in logics:
                logic.on_block_restored(dim, wpos[0], wpos[1], wpos[2], bname)
