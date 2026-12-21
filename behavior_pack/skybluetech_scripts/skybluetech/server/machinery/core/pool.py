# coding=utf-8
import traceback

from mod_log import logger
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
"机器实例的创建、查询、移除及缓存失效; 不注册游戏事件监听。"
from skybluetech_scripts.skybluetech.common.define.facing import (
    DXYZ_FACING,
    FACING_DXYZ,
)
from skybluetech_scripts.skybluetech.common.mini_jei.core.collection_define import (
    AddRecipesChangedListener,
)
from skybluetech_scripts.tooldelta.utils.timer import ExecLater

from .registry import TryGetMachineCls
from . import slow_ticking

# TYPE_CHECKING
if 0 > 1:
    import typing

    from ..basic.base_machine import BaseMachine
# TYPE_CHECKING END


cached_machines = {}  # type: dict[tuple[int, int, int, int], BaseMachine]
_global_tick_machines = {}  # type: dict[tuple[int, int, int, int], BaseMachine]
_global_tick_snapshot = ()

_invalidated_positions = set()  # type: set[tuple[int, int, int, int]]
"本 tick 内被请求失效的机器坐标, tick 末统一派发。"
_flush_scheduled = False
"是否已经排好一次派发, 避免同一 tick 内重复排队。"


def InvalidateMachineCachesLater(dim, positions):
    # type: (int, typing.Iterable[tuple[int, int, int]]) -> None
    """
    把一批坐标上机器的缓存失效请求排到本 tick 结束后统一派发。

    管网重建会在一次事件里连续拆建多条网络, 同一台机器可能被反复命中;
    合并成 tick 末一次派发, 既避免重复回调, 也避免机器代码在管网拆到
    一半时被同步唤起。
    """
    global _flush_scheduled
    _invalidated_positions.update((dim, x, y, z) for x, y, z in positions)
    if not _flush_scheduled:
        _flush_scheduled = True
        ExecLater(0, _flush_invalidated_machine_caches)


def _flush_invalidated_machine_caches():
    # type: () -> None
    "派发本 tick 内积攒的失效请求; 期间已被卸载的机器直接跳过。"
    global _flush_scheduled
    _flush_scheduled = False
    positions = list(_invalidated_positions)
    _invalidated_positions.clear()
    for pos in positions:
        m = cached_machines.get(pos)
        if m is not None:
            m.handler.CallOnInvalidateCachesHandlers()


def TickGlobalMachines():
    # type: () -> None
    global _global_tick_snapshot
    if _global_tick_snapshot is None:
        _global_tick_snapshot = tuple(_global_tick_machines.items())
    for key, machine in _global_tick_snapshot:
        # 前一台机器的回调可能已移除或替换当前位置的实例。
        if _global_tick_machines.get(key) is not machine:
            continue
        try:
            machine.handler.CallOnTickingHandlers(global_tick=True)
        except Exception:
            logger.error("Global tick failed for %s at %s\n%s", machine.block_name,
                         key, traceback.format_exc())


def _get_machine(dimension, x, y, z, machine_cls):
    # type: (int, int, int, int, type[BaseMachine]) -> BaseMachine
    cache = cached_machines.get((dimension, x, y, z))
    if cache is not None:
        return cache
    return LoadMachine(dimension, x, y, z, machine_cls)


def GetNearbyMachines(
    dim,  # type: int
    x,  # type: int
    y,  # type: int
    z,  # type: int
    spec_facing=(),  # type: tuple[int, ...]
):
    if spec_facing:
        facings = {FACING_DXYZ[i]: i for i in spec_facing}
    else:
        facings = DXYZ_FACING
    for (dx, dy, dz), facing in facings.items():
        m = GetLoadedMachine(dim, x + dx, y + dy, z + dz)
        if m is not None:
            yield m, facing


def GetMachineWithoutCls(dimension, x, y, z, block_id=None):
    # type: (int, int, int, int, str | None) -> BaseMachine | None
    bname = block_id or (CF.CreateBlockInfo(LEVEL_ID).GetBlockNew(
        (x, y, z),
        dimension,
    ) or {}).get("name")
    if bname is None:
        return None
    block_cls = TryGetMachineCls(bname)
    if block_cls is None:
        return None
    return _get_machine(dimension, x, y, z, block_cls)


def GetLoadedMachine(dimension, x, y, z):
    # type: (int, int, int, int) -> BaseMachine | None
    return cached_machines.get((dimension, x, y, z))


def InvalidateNearbyCaches(dim, x, y, z):
    # type: (int, int, int, int) -> None
    "失效 (x,y,z) 周围 6 个邻居机器的缓存, 方块放置/移除/区块装卸/邻居变化时调用。"
    for dx, dy, dz in DXYZ_FACING:
        m = cached_machines.get((dim, x + dx, y + dy, z + dz))
        if m is not None:
            m.handler.CallOnInvalidateCachesHandlers()


def PopMachine(dimension, x, y, z, machine_cls):
    # type: (int, int, int, int, type[BaseMachine]) -> BaseMachine
    machine = PopMachineStrict(dimension, x, y, z)
    if machine is not None:
        return machine
    bdata = CF.CreateBlockEntityData(LEVEL_ID).GetBlockEntityData(dimension, (x, y, z))
    if bdata is None:
        raise RuntimeError("BlockEntityData load failed")
    return machine_cls(dimension, x, y, z, bdata)


def PopMachineStrict(dimension, x, y, z):
    # type: (int, int, int, int) -> BaseMachine | None
    global _global_tick_snapshot
    key = (dimension, x, y, z)
    machine = cached_machines.pop(key, None)
    if _global_tick_machines.pop(key, None) is not None:
        _global_tick_snapshot = None
    if machine is not None:
        slow_ticking.discard(machine.handler)
        from ... import transferlib
        transferlib.invalidate()
    return machine


def LoadMachine(dimension, x, y, z, machine_cls):
    # type: (int, int, int, int, type[BaseMachine]) -> BaseMachine
    "从方块实体数据创建并登记实例; 区块加载时替换该位置的旧缓存。"
    global _global_tick_snapshot
    bdata = CF.CreateBlockEntityData(LEVEL_ID).GetBlockEntityData(dimension, (x, y, z))
    if bdata is None:
        raise RuntimeError(
            "BlockEntityData load failed in %d ~ %d %d %d" % (dimension, x, y, z)
        )
    old = GetLoadedMachine(dimension, x, y, z)
    if old is not None:
        slow_ticking.discard(old.handler)
    machine = machine_cls(dimension, x, y, z, bdata)
    key = (dimension, x, y, z)
    cached_machines[key] = machine
    if machine.use_global_tick:
        _global_tick_machines[key] = machine
        _global_tick_snapshot = None
    elif _global_tick_machines.pop(key, None) is not None:
        _global_tick_snapshot = None
    from ... import transferlib
    transferlib.prepare(machine)
    InvalidateNearbyCaches(dimension, x, y, z)
    return machine


def RefreshMachinesForRecipes(collection_name=None):
    # type: (str | None) -> None
    "配方集合变更后刷新受影响的已加载机器。"
    for machine in list(cached_machines.values()):
        if not hasattr(machine, "recheck_recipe"):
            continue
        recipes = getattr(machine, "recipes", None)
        if collection_name is not None:
            mach_col = getattr(recipes, "collection_name", None)
            if machine.block_name != collection_name and mach_col != collection_name:
                continue
        if getattr(machine, "_batch", None) is not None:
            continue
        try:
            if hasattr(machine, "recipe_index") and machine.recipe_index is not None:
                current = getattr(machine, "current_recipe", None)
                if current is not None and recipes is not None:
                    found_idx = None
                    for idx, rcp in enumerate(recipes):
                        if rcp is current or (hasattr(rcp, "equals") and rcp.equals(current)):
                            found_idx = idx
                            break
                    if found_idx is not None:
                        machine.recipe_index = found_idx
                        continue
                if recipes is None or not (0 <= machine.recipe_index < len(recipes)):
                    machine.recipe_index = None
                    machine.recheck_recipe()
                continue
            machine.recheck_recipe()
        except Exception:
            logger.error(
                "Refresh machine %s after recipe update failed\n%s",
                machine.block_name,
                traceback.format_exc(),
            )


def _on_recipes_collection_changed(collection, _action, *_args):
    RefreshMachinesForRecipes(collection.collection_name)


AddRecipesChangedListener(_on_recipes_collection_changed)
