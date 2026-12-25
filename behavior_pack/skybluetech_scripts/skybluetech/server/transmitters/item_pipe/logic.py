# coding=utf-8
from skybluetech_scripts.tooldelta.srv import (
    GetBlockInfoComp,
    GetBlockStateComp,
    GetItemComp,
)
from skybluetech_scripts.skybluetech.common.define.id_enum import Machinery
from skybluetech_scripts.skybluetech.server.container_items import (
    GetContainerItem,
    SetContainerItem,
)


from skybluetech_scripts.tooldelta.define.item import Item
from skybluetech_scripts.tooldelta.events.server import (
    BlockRemoveServerEvent,
    ContainerItemChangedServerEvent,
    EntityPlaceBlockAfterServerEvent,
    ItemPullOutCustomContainerServerEvent,
    ItemPushInCustomContainerServerEvent,
)
from skybluetech_scripts.tooldelta.utils.py_comp import py2_xrange
from skybluetech_scripts.tooldelta.utils.timer import Delay

from ..base.logic import LogicModule
from ..constants import CHEST_CONTAINERS, COMMON_CONTAINERS
from .define import ItemPipeAccessPoint, ItemPipeNetwork

MISSING = object()
_HORIZONTAL_OFFSETS = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1))
_ITEM_CONTAINER_CLS = None
_GET_LOADED_MACHINE = None

# TYPE_CHECKING
if 0 > 1:
    import typing

    PosData = typing.Tuple[int, int, int]  # x y z
    PosDataWithFacing = typing.Tuple[int, int, int, int]  # x y z facing
# TYPE_CHECKING END

# 输入型网络: 网络向此容器输入物品
# 输出型网络: 网络向此容器提取物品
#
# 读取容器内容统一走容器 API + 跨 tick 缓存, 不区分机器与普通
# 容器; 只在真正写入某个槽位时构造 ItemPushInCustomContainerServerEvent /
# ItemPullOutCustomContainerServerEvent 广播一次来验证这一次取出 / 存入:
# 机器在 machinery/listeners/event_listener.py 里按 item_input_slots / item_output_slots / IsValidInput
# 否决(容器里不属于机器物品槽位的格子因此不会被塞东西), 附属模组同样可以否决。
# 被否决的槽位直接跳过, 不产生任何写入。
# 分面白名单在枚举候选槽位时按接入点筛选，不替代上述事件校验。

# todo: 后续优化:
#       1. 添加物品过滤功能
#       2. 如果找到了可投递的容器, 下次优先向此容器进行投递, 提高命中率

_block_tags_cache = {}  # type: dict[str, set[str]]
_BLOCKED_BLOCK_NAMES = frozenset((Machinery.SPECIALIZED_GROWTH_CHAMBER,))


class _ContainerSlotSummary(object):
    """容器空槽与未满可合并槽位摘要，供写入路径 O(1) 跳过满箱并直达候选槽。"""

    __slots__ = ("size", "empty", "partial", "unknown")

    def __init__(self, size):
        # type: (int) -> None
        self.size = size
        self.empty = set()  # type: set[int]
        self.partial = {}  # type: dict[tuple[str, int], set[int]]
        self.unknown = set(py2_xrange(size))  # type: set[int]

    def update(self, slot, old_item, new_item):
        # type: (int, object, Item | None) -> None
        self.unknown.discard(slot)
        if old_item is not MISSING:
            if old_item is None:
                self.empty.discard(slot)
            else:
                old_key = (old_item.newItemName, old_item.newAuxValue)
                bucket = self.partial.get(old_key)
                if bucket is not None:
                    bucket.discard(slot)
                    if not bucket:
                        del self.partial[old_key]
        if new_item is None:
            self.empty.add(slot)
        elif (
            not new_item.durability
            and not new_item.enchantData
            and not new_item.modEnchantData
            and new_item.count < new_item.GetBasicInfo().maxStackSize
        ):
            key = (new_item.newItemName, new_item.newAuxValue)
            bucket = self.partial.get(key)
            if bucket is None:
                self.partial[key] = {slot}
            else:
                bucket.add(slot)

    def invalidate_slot(self, slot, old_item):
        # type: (int, object) -> None
        if old_item is not MISSING:
            if old_item is None:
                self.empty.discard(slot)
            else:
                old_key = (old_item.newItemName, old_item.newAuxValue)
                bucket = self.partial.get(old_key)
                if bucket is not None:
                    bucket.discard(slot)
                    if not bucket:
                        del self.partial[old_key]
        if 0 <= slot < self.size:
            self.unknown.add(slot)


def is_item_pipe(blockName):
    # type: (str) -> bool
    tags = _block_tags_cache.get(blockName)
    if tags is None:
        tags = _block_tags_cache[blockName] = set(
            GetBlockInfoComp().GetBlockTags(blockName)
        )
    return "skybluetech_item_pipe" in tags


def isContainer(blockName, dim=None, xyz=None):
    # type: (str, int | None, tuple[int, int, int] | None) -> bool
    "方块是否为可连接的物品容器: 只要能获取到容器大小即可连接。"
    if blockName in _BLOCKED_BLOCK_NAMES:
        return False
    if blockName == Machinery.MINER and dim is not None and xyz is not None:
        states = GetBlockStateComp().GetBlockStates(xyz, dim)
        return states is not None and states.get("skybluetech:layer") == 1
    if dim is not None and xyz is not None:
        size = GetItemComp().GetContainerSize(xyz, dim)
        if size is not None and size > 0:
            return True
    tags = _block_tags_cache.get(blockName)
    if tags is None:
        tags = _block_tags_cache[blockName] = set(
            GetBlockInfoComp().GetBlockTags(blockName)
        )
    return "skybluetech_container" in tags


def can_connect_item_container_face(block_name, dim, pos, face):
    if block_name != Machinery.MINER:
        return True
    return face == 1


def _broadcast_push_in(dim, pos, slot, item, block_name):
    # type: (int, PosData, int, Item, str) -> bool
    "广播存入事件, 返回监听者是否允许把物品写入该槽位。"
    event = ItemPushInCustomContainerServerEvent(
        item=item,
        collectionName=block_name,
        collectionIndex=slot,
        x=pos[0],
        y=pos[1],
        z=pos[2],
        dimension=dim,
        _orig={},
    )
    return not event.broadcast()._orig.get("cancel", False)


def _broadcast_pull_out(dim, pos, slot, item, block_name):
    # type: (int, PosData, int, Item, str) -> bool
    "广播取出事件, 返回监听者是否允许从该槽位取出物品。"
    event = ItemPullOutCustomContainerServerEvent(
        item=item,
        collectionName=block_name,
        collectionIndex=slot,
        x=pos[0],
        y=pos[1],
        z=pos[2],
        dimension=dim,
        _orig={},
    )
    return not event.broadcast()._orig.get("cancel", False)


def _set_slot_item(dim, pos, slot, item):
    # type: (int, PosData, int, Item | None) -> bool
    "写入槽位; 物品为空或数量为 0 时清空该槽位。"
    return SetContainerItem(pos, slot, dim, item)


def _calc_move_count(source_item, target_item):
    # type: (Item, Item | None) -> int
    "目标槽位本次能接纳的物品数量, 0 表示放不进去。"
    if target_item is None:
        return min(source_item.count, source_item.GetBasicInfo().maxStackSize)
    if target_item.StackFull() or not target_item.CanMerge(source_item):
        return 0
    return min(
        source_item.count, target_item.GetBasicInfo().maxStackSize - target_item.count
    )


def PostItemIntoNetworks(dim, xyz, item, networks):
    # type: (int, tuple[int, int, int], Item, set[ItemPipeNetwork] | None) -> None | Item
    "向网络发送物品, 返回剩余物品"
    if logic_module.is_blocked_target(dim, xyz):
        return item
    item = item.copy()
    if networks is None:
        x, y, z = xyz
        networks = set(
            logic_module
            .GetContainerNode(dim, x, y, z, enable_cache=True)
            .get_outputs()
            .values()
        )
    for network in networks:
        transfer_speed = network.transfer_speed
        for ap in network.get_input_access_points():
            if xyz == ap.target_pos:
                # 别自己给自己装东西 !
                continue
            ret_item = PushItemToGenericContainer(ap, item, transfer_speed)
            if ret_item is None:
                return None
            item = ret_item
    return item


def _push_item_to_container(dim, xyz, face, item, limit_count=None):
    # type: (int, tuple[int, int, int], int, Item, int | None) -> Item | None
    """
    把物品放满容器的各个槽位, 返回剩余物品 (全部放入则返回 None)。

    不区分机器与普通容器: 逐个槽位读出物品, 能放下的槽位先广播存入事件, 被否决就跳过;
    只放入 limit_count 个物品, 超出 limit_count 的部分与没放下的部分一并作为剩余物品返回。
    """
    if logic_module.is_blocked_target(dim, xyz):
        return item
    rest = item.copy()
    if limit_count is not None:
        rest.count = int(min(rest.count, limit_count))
    overflow_count = item.count - rest.count
    container_size = GetItemComp().GetContainerSize(xyz, dim)
    if container_size is None or container_size <= 0:
        return item
    block_name = (GetBlockInfoComp().GetBlockNew(xyz, dim) or {}).get("name") or ""
    input_machine = _get_loaded_item_container(dim, xyz)
    slots = _filter_machine_slots_for_access(
        dim, xyz, face, tuple(py2_xrange(container_size)), True, input_machine
    )
    for slot_pos in slots:
        if rest.count <= 0:
            break
        orig_item = GetContainerItem(xyz, slot_pos, dim, True)
        orig_item = Item.from_dict(orig_item) if orig_item is not None else None
        move_count = _calc_move_count(rest, orig_item)
        if move_count <= 0:
            continue
        piece = rest.copy()
        piece.count = move_count
        if input_machine is not None and not input_machine.IsValidInput(slot_pos, piece):
            continue
        if not _broadcast_push_in(dim, xyz, slot_pos, piece, block_name):
            continue
        if orig_item is not None:
            orig_item.count += move_count
        if _set_slot_item(dim, xyz, slot_pos, orig_item or piece):
            rest.count -= move_count
    if rest.count <= 0 and overflow_count <= 0:
        return None
    rest.count += overflow_count
    return rest


def _get_slot_summary(network, xyz, size):
    # type: (ItemPipeNetwork, tuple[int, int, int], int) -> _ContainerSlotSummary
    summary = network._cache_slot_summary.get(xyz)
    if summary is not None and summary.size == size:
        return summary
    summary = _ContainerSlotSummary(size)
    slotitems = network._cache_slotitems.get(xyz)
    if slotitems:
        for slot_pos, cached_item in slotitems.items():
            if 0 <= slot_pos < size:
                summary.update(slot_pos, MISSING, cached_item)
    network._cache_slot_summary[xyz] = summary
    return summary


def PushItemToNetworkAccessPoint(network, ap, item, limit_count=None):
    # type: (ItemPipeNetwork, ItemPipeAccessPoint, Item, int | None) -> tuple[Item | None, bool]
    """
    复用管网跨 tick 容器缓存与槽位摘要向接入点目标投递物品。

    Returns:
        tuple[Item | None, bool]: (剩余物品, 是否有可放槽位被机器或事件监听否决)
    """
    if item is None or item.count <= 0:
        return None, False
    if limit_count is not None and limit_count <= 0:
        return item, False
    dim = network.dim
    xyz = ap.target_pos
    blocked = logic_module.blocked_block_names
    if blocked and _get_block_name(network, xyz) in blocked:
        return item, False
    all_slots = _get_container_slotposes(network, xyz)[0]
    if not all_slots:
        return item, False
    input_machine = _get_loaded_item_container(dim, xyz)
    if input_machine is not None:
        slots = _filter_machine_slots_for_access(
            dim, xyz, ap.access_facing, all_slots, True, input_machine
        )
        if not slots:
            return item, False
    else:
        slots = all_slots

    summary = _get_slot_summary(network, xyz, len(all_slots))
    can_merge_item = not (
        item.durability or item.enchantData or item.modEnchantData
    )
    item_key = (item.newItemName, item.newAuxValue)
    fully_cached = not summary.unknown
    if fully_cached:
        empty = summary.empty
        partial = summary.partial.get(item_key) if can_merge_item else None
        if not empty and not partial:
            return item, False
        if empty and partial:
            candidates = sorted(empty | partial)
        elif empty:
            candidates = sorted(empty)
        else:
            candidates = sorted(partial)
        if input_machine is not None:
            allowed = set(slots)
            candidates = [s for s in candidates if s in allowed]
            if not candidates:
                return item, False
    else:
        candidates = slots

    rest = item.copy()
    if limit_count is not None:
        rest.count = int(min(rest.count, limit_count))
    overflow_count = item.count - rest.count
    block_name = _get_block_name(network, xyz)
    had_rejected = False
    pending_writes = []  # type: list[tuple[int, Item, int]]
    cache_ver = network._cache_version

    for slot_pos in candidates:
        if rest.count <= 0:
            break
        if not fully_cached and slot_pos not in summary.unknown:
            partial_set = summary.partial.get(item_key) if can_merge_item else None
            if slot_pos not in summary.empty and (
                partial_set is None or slot_pos not in partial_set
            ):
                continue
        orig_item = _get_container_item(network, xyz, slot_pos)
        move_count = _calc_move_count(rest, orig_item)
        if move_count <= 0:
            continue
        piece = rest.copy()
        piece.count = move_count
        if input_machine is not None and not input_machine.IsValidInput(slot_pos, piece):
            had_rejected = True
            continue
        if not _broadcast_push_in(dim, xyz, slot_pos, piece, block_name):
            had_rejected = True
            continue
        if network._cache_version != cache_ver:
            # 广播期间外部监听修改了管网容器，停止继续基于旧快照规划写入
            break
        if orig_item is not None:
            write_item = orig_item.copy()
            write_item.count += move_count
        else:
            write_item = piece
        pending_writes.append((slot_pos, write_item, move_count))
        rest.count -= move_count

    if pending_writes:
        failed_count = 0
        for slot_pos, write_item, move_count in pending_writes:
            if _set_slot_item(dim, xyz, slot_pos, write_item):
                _invalidate_container(network, xyz, slot=slot_pos)
            else:
                failed_count += move_count
        if failed_count:
            rest.count += failed_count

    if rest.count <= 0 and overflow_count <= 0:
        return None, had_rejected
    rest.count += overflow_count
    return rest, had_rejected


def PushItemToGenericContainer(ap, item, limit_count=None):
    # type: (ItemPipeAccessPoint, Item, int | None) -> Item | None
    "把物品投入接入点所对的容器, 返回剩余物品。"
    network = ap.get_bounded_network()
    if network is not None and network in logic_module.networks_pool:
        rest, _ = PushItemToNetworkAccessPoint(network, ap, item, limit_count)
        return rest
    return PushItemToGenericContainerEasy(
        ap.dim, ap.target_pos, ap.access_facing, item, limit_count
    )


def PushItemToGenericContainerEasy(dim, xyz, face, item, limit_count=None):
    # type: (int, tuple[int, int, int], int, Item, int | None) -> Item | None
    "把物品投入指定坐标的容器；face 从来源指向目标，返回剩余物品。"
    return _push_item_to_container(dim, xyz, face, item, limit_count)


def onMachineryPlacedLater(dim, x, y, z):
    # type: (int, int, int, int) -> None
    pass


def onNetworkTick(network):
    from ... import transferlib
    if transferlib.supports_items():
        from .transfer import tick
        tick(network)
    else:
        _legacy_network_tick(network)


def _legacy_network_tick(network, inputs=None, outputs=None, budget=None):
    # type: (ItemPipeNetwork, tuple | None, tuple | None, int | None) -> int
    tick_capacity = network.transfer_speed if budget is None else budget
    initial_capacity = tick_capacity
    slotitem_changed = {}  # type: dict[tuple[int, int, int], set[int]]
    inputs = network.get_input_access_points() if inputs is None else inputs
    outputs = network.get_output_access_points() if outputs is None else outputs
    if tick_capacity <= 0 or not inputs or not outputs:
        return 0
    inputs = tuple(
        ap for ap in inputs
        if not logic_module.is_blocked_target(ap.dim, ap.target_pos)
    )
    if not inputs:
        return 0
    outputs = tuple(
        ap for ap in outputs
        if not logic_module.is_blocked_target(ap.dim, ap.target_pos)
    )

    if not outputs:
        # 没有输出端或没有输入端时不会发生任何搬运, 也就不必广播验证事件
        return 0

    # 输出端轮询游标: 每次 tick 从下一个接入点开始扫描, 避免单个输出端长期独占容量
    output_count = len(outputs)
    start = 0
    if budget is None:
        start = network._output_cursor % output_count
        network._output_cursor = (start + 1) % output_count

    break_flag1 = False
    # 大箱子两个半箱经容器 API 暴露同一份 0-53 全局槽位, 同一 tick 内
    # 每个大箱子只允许一个输出端/输入端参与, 否则同一批物品会被重复搬移
    scanned_out_chest_pairs = set()  # type: set[tuple[tuple[int, int, int], tuple[int, int, int]]]
    scanned_in_chest_pairs = set()  # type: set[tuple[tuple[int, int, int], tuple[int, int, int]]]
    for output_index in range(output_count):
        output_ap = outputs[(start + output_index) % output_count]
        output_pos = output_ap.target_pos
        output_slotposes = _get_container_output_slots(network, output_ap)
        if not output_slotposes:
            continue

        pair_pos = _get_chest_pair(network, output_pos)

        if pair_pos is not None:
            pair_key = (min(output_pos, pair_pos), max(output_pos, pair_pos))
            if pair_key in scanned_out_chest_pairs:
                continue
            scanned_out_chest_pairs.add(pair_key)

        for output_slot in output_slotposes:
            output_item = _get_container_item(network, output_pos, output_slot)
            if output_item is None:
                continue

            # 实际搬运数受源堆叠限制；不要把 long 周期预算传入物品接口。
            count_to_send = int(min(tick_capacity, output_item.count))
            if count_to_send <= 0:
                break
            send_item = output_item.copy()
            send_item.count = count_to_send

            # 取出验证: 监听者可以否决从该槽位抽出物品
            if not _broadcast_pull_out(
                network.dim,
                output_pos,
                output_slot,
                send_item,
                _get_block_name(network, output_pos),
            ):
                continue

            for input_ap in inputs:
                input_pos = input_ap.target_pos

                if input_pos == output_pos:
                    continue
                if input_pos == pair_pos:
                    # 跳过双箱子的另一半, 避免同一容器互相搬运
                    continue

                # 输入端同一 tick 也只允许大箱子的一个半箱参与投递
                ipair_pos = _get_chest_pair(network, input_pos)
                if ipair_pos is not None:
                    ipair_key = (
                        min(input_pos, ipair_pos),
                        max(input_pos, ipair_pos),
                    )
                    if ipair_key in scanned_in_chest_pairs:
                        continue
                    scanned_in_chest_pairs.add(ipair_key)

                break_flag2 = False
                input_machine = _get_loaded_item_container(network.dim, input_pos)
                input_slotposes = _get_container_input_slots(network, input_ap, input_machine)
                if not input_slotposes:
                    continue
                input_name = _get_block_name(network, input_pos)
                for input_slot in input_slotposes:
                    input_item = _get_container_item(network, input_pos, input_slot)
                    move_count = _calc_move_count(send_item, input_item)
                    if move_count <= 0:
                        continue

                    # 存入验证: 对已加载机器先做同步 IsValidInput 预过滤，减少无效广播；
                    # 通过后再广播以保持第三方监听兼容。
                    piece = send_item.copy()
                    piece.count = move_count
                    if input_machine is not None and not input_machine.IsValidInput(input_slot, piece):
                        continue
                    if not _broadcast_push_in(
                        network.dim, input_pos, input_slot, piece, input_name
                    ):
                        continue

                    if input_item is None:
                        network._cache_slotitems[input_pos][input_slot] = piece
                    else:
                        input_item.count += move_count
                        network._cache_slotitems[input_pos][input_slot] = input_item
                    send_item.count -= move_count
                    output_item.count -= move_count
                    tick_capacity -= move_count

                    slotitem_changed.setdefault(input_pos, set()).add(input_slot)
                    slotitem_changed.setdefault(output_pos, set()).add(output_slot)

                    if output_item.count <= 0:
                        # 输出槽物品已全部投递
                        network._cache_slotitems[output_pos][output_slot] = None
                        break_flag2 = True
                        break
                    else:
                        network._cache_slotitems[output_pos][output_slot] = output_item
                    if tick_capacity <= 0:
                        break_flag1 = break_flag2 = True
                        break
                    if send_item.count <= 0:
                        # 物品已全部投递, 无需再扫描其他输入接入点
                        break_flag2 = True
                        break

                if break_flag2:
                    break
        if break_flag1:
            break

    # 先收集本次 tick 所有待写回槽位: SetContainerItem 会同步触发容器变化
    # 事件并使缓存失效, 若边写边读缓存, 配对半箱的写回会被"缓存中途失效"
    # 逻辑丢弃, 导致源箱扣减少于目标增加 (刷物)
    pending_writes = {}  # type: dict[tuple[int, int, int], list[tuple[int, Item | None]]]
    for pos, changed_slots in slotitem_changed.items():
        slotitems = network._cache_slotitems.get(pos)
        if slotitems is None:
            # 缓存中途被外部事件失效, 放弃本次写回, 下次 tick 重新读取
            continue
        writes = []
        for slot in changed_slots:
            item = slotitems.get(slot, MISSING)
            if item is MISSING:
                continue
            writes.append((slot, item))
        if writes:
            pending_writes[pos] = writes

    for pos, writes in pending_writes.items():
        for slot, item in writes:
            SetContainerItem(pos, slot, network.dim, item)
        # 自己写回后同样标记失效, 下次 tick 与引擎实际状态重新对齐
        _invalidate_container(network, pos)

    return initial_capacity - tick_capacity


def _get_container_item(network, xyz, slot):
    # type: (ItemPipeNetwork, tuple[int, int, int], int) -> Item | None
    cache = network._cache_slotitems.get(xyz)
    if cache is None:
        cache = network._cache_slotitems[xyz] = {}
    elif slot in cache:
        return cache[slot]
    res = GetContainerItem(xyz, slot, network.dim, True)
    res = Item.from_dict(res) if res is not None else None
    if res is not None and (res.count <= 0 or res.id in ("", "minecraft:air")):
        res = None
    cache[slot] = res
    summary = network._cache_slot_summary.get(xyz)
    if summary is not None and 0 <= slot < summary.size:
        summary.update(slot, MISSING, res)
    return res


def _get_container_slotposes(network, xyz):
    # type: (ItemPipeNetwork, tuple[int, int, int]) -> tuple[tuple[int, ...], tuple[int, ...]]
    "获取容器的 (输入槽位, 输出槽位), 跨 tick 缓存到网络上"
    cached = network._cache_slotposes.get(xyz, MISSING)
    if cached is not MISSING:
        return cached
    # 不区分机器与普通容器: 所有槽位都是候选, 该不该收 / 该不该放由事件监听者判定
    size = GetItemComp().GetContainerSize(xyz, network.dim)
    if size is None or size <= 0:
        res = ((), ())
    else:
        slot_range = tuple(py2_xrange(size))
        res = (slot_range, slot_range)
    network._cache_slotposes[xyz] = res
    return res


def _get_loaded_item_container(dim, xyz):
    # type: (int, tuple[int, int, int]) -> object
    global _ITEM_CONTAINER_CLS, _GET_LOADED_MACHINE
    if _ITEM_CONTAINER_CLS is None:
        # 机器模块也会导入管道接口，延迟导入避免初始化时形成循环依赖。
        from skybluetech_scripts.skybluetech.server.machinery.basic.item_container import ItemContainer
        from skybluetech_scripts.skybluetech.server.machinery.core.pool import GetLoadedMachine

        _ITEM_CONTAINER_CLS = ItemContainer
        _GET_LOADED_MACHINE = GetLoadedMachine
    machine = _GET_LOADED_MACHINE(dim, xyz[0], xyz[1], xyz[2])
    return machine if isinstance(machine, _ITEM_CONTAINER_CLS) else None


def _filter_machine_slots_for_access(dim, xyz, access_facing, slots, is_input, machine=MISSING):
    # type: (int, tuple[int, int, int], int, tuple[int, ...], bool, object) -> tuple[int, ...]
    "对已加载的 ItemContainer 始终按 item_input_slots / item_output_slots 与分面白名单收敛候选槽位。"
    if machine is MISSING:
        machine = _get_loaded_item_container(dim, xyz)
    if machine is None:
        return slots
    slots_by_face = (
        machine.item_input_slots_by_face if is_input
        else machine.item_output_slots_by_face
    )
    if slots_by_face is None:
        allowed_slots = (
            machine.GetItemInputSlotsForFace(None) if is_input
            else machine.GetItemOutputSlotsForFace(None)
        )
    else:
        relative_face = machine.GetRelativeFacingFromAccessFacing(access_facing)
        allowed_slots = (
            machine.GetItemInputSlotsForFace(relative_face) if is_input
            else machine.GetItemOutputSlotsForFace(relative_face)
        )
    if not allowed_slots:
        return ()
    return tuple(slot for slot in slots if slot in allowed_slots)


def _get_container_input_slots(network, ap, machine=MISSING):
    # type: (ItemPipeNetwork, ItemPipeAccessPoint, object) -> tuple[int, ...]
    return _filter_machine_slots_for_access(
        network.dim, ap.target_pos, ap.access_facing,
        _get_container_slotposes(network, ap.target_pos)[0], True, machine
    )


def _get_container_output_slots(network, ap, machine=MISSING):
    # type: (ItemPipeNetwork, ItemPipeAccessPoint, object) -> tuple[int, ...]
    return _filter_machine_slots_for_access(
        network.dim, ap.target_pos, ap.access_facing,
        _get_container_slotposes(network, ap.target_pos)[1], False, machine
    )


def _get_block_name(network, xyz):
    # type: (ItemPipeNetwork, tuple[int, int, int]) -> str
    res = network._cache_block_names.get(xyz, MISSING)
    if res is MISSING:
        res = network._cache_block_names[xyz] = (GetBlockInfoComp().GetBlockNew(
            xyz,
            network.dim,
        ) or {}).get("name") or ""
    return res


def _get_chest_pair_raw(dim, xyz):
    # type: (int, tuple[int, int, int]) -> tuple[int, int, int] | None
    pair = GetBlockInfoComp().GetChestPairedPosition(xyz, dim)
    return tuple(pair) if pair is not None else None


def _get_chest_pair(network, xyz):
    # type: (ItemPipeNetwork, tuple[int, int, int]) -> tuple[int, int, int] | None
    cached = network._cache_chest_pairs.get(xyz, MISSING)
    if cached is not MISSING:
        return cached
    if _get_block_name(network, xyz) not in CHEST_CONTAINERS:
        network._cache_chest_pairs[xyz] = None
        return None
    pair = _get_chest_pair_raw(network.dim, xyz)
    network._cache_chest_pairs[xyz] = pair
    return pair


def _invalidate_container(network, xyz, invalidate_structure=False, slot=None):
    # type: (ItemPipeNetwork, tuple[int, int, int], bool, int | None) -> None
    "容器内容/方块变化后使该容器的缓存失效, 下次 tick 重新读取"
    network.wake_transfer()
    if invalidate_structure:
        network._cache_endpoints.clear()
        old_pair = network._cache_chest_pairs.pop(xyz, MISSING)
        network._cache_block_names.pop(xyz, None)
        network._cache_slotposes.pop(xyz, None)
        network._cache_slotitems.pop(xyz, None)
        network._cache_slot_summary.pop(xyz, None)
        if old_pair is not MISSING and old_pair is not None and old_pair != xyz:
            network._cache_chest_pairs.pop(old_pair, None)
            network._cache_block_names.pop(old_pair, None)
            network._cache_slotposes.pop(old_pair, None)
            network._cache_slotitems.pop(old_pair, None)
            network._cache_slot_summary.pop(old_pair, None)
        return
    # 大箱子两个半箱共享同一个容器视图, 且事件槽号按半箱上报, 内容变化时整箱失效另一半与自身
    pair_pos = _get_chest_pair(network, xyz)
    if pair_pos is None and slot is not None:
        slotitems = network._cache_slotitems.get(xyz)
        old_item = slotitems.pop(slot, MISSING) if slotitems is not None else MISSING
        summary = network._cache_slot_summary.get(xyz)
        if summary is not None:
            summary.invalidate_slot(slot, old_item)
        return
    network._cache_slotitems.pop(xyz, None)
    network._cache_slot_summary.pop(xyz, None)
    if pair_pos is not None and pair_pos != xyz:
        network._cache_slotitems.pop(pair_pos, None)
        network._cache_slot_summary.pop(pair_pos, None)


logic_module = LogicModule(
    ItemPipeNetwork,
    ItemPipeAccessPoint,
    transmitter_check_func=is_item_pipe,
    transmittable_block_check_func=isContainer,
    on_transmittable_block_placed_later=onMachineryPlacedLater,
    on_network_tick=onNetworkTick,
    blocked_block_names=_BLOCKED_BLOCK_NAMES,
    native_face_check_func=can_connect_item_container_face,
)
logic_module.transfer_capability = "radium:item"


def _invalidate_pos_networks(dim, pos, invalidated_networks, invalidate_structure=False, slot=None):
    # type: (int, tuple[int, int, int], set[ItemPipeNetwork], bool, int | None) -> tuple[int, int, int] | None
    cnode = logic_module.container_nodes_pool.get((dim, pos))
    if cnode is None:
        return None
    found_pair = None
    for network in cnode.inputs.values():
        if network is not None and network not in invalidated_networks:
            if not invalidate_structure and found_pair is None:
                found_pair = _get_chest_pair(network, pos)
            _invalidate_container(
                network, pos, invalidate_structure=invalidate_structure, slot=slot
            )
            invalidated_networks.add(network)
    for network in cnode.outputs.values():
        if network is not None and network not in invalidated_networks:
            if not invalidate_structure and found_pair is None:
                found_pair = _get_chest_pair(network, pos)
            _invalidate_container(
                network, pos, invalidate_structure=invalidate_structure, slot=slot
            )
            invalidated_networks.add(network)
    return found_pair


def InvalidateContainerCaches(dim, pos, slot=None):
    # type: (int, tuple[int, int, int], int | None) -> None
    "使连接到该容器及其配对半箱的物品管网络缓存失效。"
    pos = (pos[0], pos[1], pos[2])
    invalidated_networks = set()  # type: set[ItemPipeNetwork]
    cnode = logic_module.container_nodes_pool.get((dim, pos))
    if cnode is not None:
        pair_pos = _invalidate_pos_networks(dim, pos, invalidated_networks, slot=slot)
        if pair_pos is not None and pair_pos != pos:
            _invalidate_pos_networks(dim, pair_pos, invalidated_networks)
        return
    # 大箱子: 物品变化事件只携带实际发生变化的半箱坐标, 而管道可能只连接了
    # 另一个半箱。仅当水平邻居存在已连接容器节点时才查询配对半箱，避免全图所有容器变化穿透 C++。
    x, y, z = pos
    pool = logic_module.container_nodes_pool
    has_connected_chest_neighbor = False
    for dx, dy, dz in _HORIZONTAL_OFFSETS:
        ncnode = pool.get((dim, (x + dx, y + dy, z + dz)))
        if ncnode is None:
            continue
        neighbor_pos = (x + dx, y + dy, z + dz)
        for network in ncnode.inputs.values():
            if network is not None:
                bname = network._cache_block_names.get(neighbor_pos, MISSING)
                if bname is MISSING or bname in CHEST_CONTAINERS:
                    has_connected_chest_neighbor = True
                    break
        if has_connected_chest_neighbor:
            break
        for network in ncnode.outputs.values():
            if network is not None:
                bname = network._cache_block_names.get(neighbor_pos, MISSING)
                if bname is MISSING or bname in CHEST_CONTAINERS:
                    has_connected_chest_neighbor = True
                    break
        if has_connected_chest_neighbor:
            break
    if not has_connected_chest_neighbor:
        return
    pair_pos = _get_chest_pair_raw(dim, pos)
    if pair_pos is not None and pair_pos != pos:
        _invalidate_pos_networks(dim, pair_pos, invalidated_networks)


def _invalidate_chest_structure(dim, pos):
    # type: (int, tuple[int, int, int]) -> None
    "箱子放置或拆除后，清理自身及水平相邻坐标的箱子配对与槽位缓存。"
    x, y, z = pos
    positions = (
        pos,
        (x + 1, y, z),
        (x - 1, y, z),
        (x, y, z + 1),
        (x, y, z - 1),
    )
    for p in positions:
        _invalidate_pos_networks(dim, p, set(), invalidate_structure=True)


@ContainerItemChangedServerEvent.Listen()
def onContainerItemChanged(event):
    # type: (ContainerItemChangedServerEvent) -> None
    pos = event.pos
    if pos is None:
        return
    InvalidateContainerCaches(event.dimensionId, pos, slot=event.slot)


@EntityPlaceBlockAfterServerEvent.Listen()
def onChestBlockPlaced(event):
    # type: (EntityPlaceBlockAfterServerEvent) -> None
    if event.fullName in CHEST_CONTAINERS:
        _invalidate_chest_structure(event.dimensionId, (event.x, event.y, event.z))


@BlockRemoveServerEvent.Listen()
@Delay(0)
def onChestBlockRemoved(event):
    # type: (BlockRemoveServerEvent) -> None
    if event.fullName in CHEST_CONTAINERS:
        _invalidate_chest_structure(event.dimension, (event.x, event.y, event.z))


BlockRemoveServerEvent.AddExtraBlocks(COMMON_CONTAINERS)
