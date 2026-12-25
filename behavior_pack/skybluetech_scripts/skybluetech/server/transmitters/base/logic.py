# coding=utf-8
from skybluetech_scripts.tooldelta.srv import (
    GetBlockEntityDataComp,
    GetBlockInfoComp,
    GetBlockStateComp,
    GetChunkSourceComp,
)
from collections import deque
from weakref import WeakValueDictionary

from skybluetech_scripts.skybluetech.common.define.facing import (
    NEIGHBOR_BLOCKS_ENUM,
    OPPOSITE_FACING,
)
from skybluetech_scripts.skybluetech.common.misc.transmitter import TransmitterType
from skybluetech_scripts.tooldelta.utils.timer import Delay, ExecLater

from skybluetech_scripts.tooldelta.events.event_bus import GetMCServerEventBus
from skybluetech_scripts.tooldelta.events.server import (
    BlockNeighborChangedServerEvent,
    BlockRemoveServerEvent,
    ChunkAcquireDiscardedServerEvent,
    ChunkLoadedServerEvent,
    EntityPlaceBlockAfterServerEvent,
    OnSimTickServerEvent,
    ServerPlaceBlockEntityEvent,
)
from skybluetech_scripts.tooldelta.events.service import EventListenerService
from skybluetech_scripts.tooldelta.extensions.typing import Generic, TypeVar

from ..base.define import (
    AP_MODE_INPUT,
    AP_MODE_OUTPUT,
    BaseAccessPoint,
    BaseNetwork,
    ContainerNode,
)
from ..constants import DXYZ_FACING, FACING_EN

# TYPE_CHECKING
if 0>1:
    import typing

    PosData = typing.Tuple[int, int, int]  # x y z
    PosDataWithFacing = typing.Tuple[int, int, int, int]  # x y z facing
# TYPE_CHECKING END

_NT = TypeVar("_NT", bound=BaseNetwork)
_APT = TypeVar("_APT", bound=BaseAccessPoint)

# 每类管线仍每 5 模拟刻结算一次。电网保留原时点，物品和流体错峰，
# 不改变同一网络内的接入点顺序、轮询游标和五刻传输额度。
_TICK_PHASES = {TransmitterType.ITEM_PIPE: 2, TransmitterType.FLUID_PIPE: 4}


class LogicModule(Generic[_NT, _APT], EventListenerService):
    _instances = {}  # type: dict[str, LogicModule]

    def __init__(
        self,
        network_cls,  # type: type[_NT]
        access_point_cls,  # type: type[_APT]
        transmitter_check_func,  # type: typing.Callable[[str], bool]
        transmittable_block_check_func,  # type: typing.Callable[[str, int, tuple[int, int, int]], bool]
        on_transmittable_block_placed_later,  # type: typing.Callable[[int, int, int, int], None]
        on_network_tick,  # type: typing.Callable[[_NT], None]
        provider_check_func=None,  # type: typing.Callable[[str, int, tuple[int, int, int, int]], bool] | None
        accepter_check_func=None,  # type: typing.Callable[[str, int, tuple[int, int, int, int]], bool] | None
        blocked_block_names=(),  # type: typing.Iterable[str]
        native_face_check_func=None,  # type: typing.Callable[[str, int, tuple[int, int, int], int], bool] | None
        extract_on_place_func=None,  # type: typing.Callable[[str], bool] | None
    ):
        EventListenerService.__init__(self, GetMCServerEventBus())
        self.network_cls = network_cls
        self.access_point_cls = access_point_cls
        self.transmitter_check_func = transmitter_check_func
        "方块是否为传输管线方块。"
        self.native_block_check = transmittable_block_check_func
        "方块是否为传输目标方块。传入(方块ID, 维度, 方块坐标), 坐标可为None(仅按名称判断, 用于被移除的方块)"
        self.native_face_check = native_face_check_func
        self.extract_on_place_func = extract_on_place_func
        self.transfer_capability = None
        self.blocked_block_names = frozenset(blocked_block_names)
        self.provider_check_func = provider_check_func
        "目标方块是否为传输源检测函数, 传入(方块ID, 维度, 方块坐标+朝向)"
        self.accepter_check_func = accepter_check_func
        "目标方块是否为传输终点检测函数, 传入(方块ID, 维度, 方块坐标+朝向)"
        self.on_network_tick = on_network_tick
        "网络 tick, 5t 触发一次网络 tick"
        self.on_transmittable_block_placed_later = on_transmittable_block_placed_later
        self.networks_pool = set()  # type: set[_NT]
        self.container_nodes_pool = {}  # type: dict[tuple[int, tuple[int, int, int]], ContainerNode[_NT]]
        self.access_points_pool = {}  # type: dict[tuple[int, int, int, int, int], _APT] # (dim, x, y, z, access_facing)
        self.nodes_pool = {}  # type: dict[int, WeakValueDictionary[tuple[int, int, int], _NT]]
        self._batch_removed_nodes = set()  # type: set[tuple[int, tuple[int, int, int]]]
        self._placed_dedup_tick = -1
        self._placed_dedup = set()  # type: set[tuple[int, int, int, int, str]]
        self.enable_listeners()
        self._instances[network_cls.__module__ + "." + network_cls.__name__] = self
        self._tick_counter = 0
        self._phase_cursor = _TICK_PHASES.get(network_cls.network_type, 0)

    def GetContainerNode(self, dim, x, y, z, exists=None, enable_cache=True):
        # type: (int, int, int, int, set[PosData] | None, bool) -> ContainerNode[_NT]
        """
        获取一个容器节点, 内含六个面的输入和提取网络。

        Args:
            dim (int): 维度 ID
            x (int): 容器 x 坐标
            y (int): 容器 y 坐标
            z (int): 容器 z 坐标
            exists (set, optional): 路径缓存set
            enable_cache (bool, optional): 是否允许使用缓存

        Returns:
            ContainerNode: 各面对应的输入和提取网络
        """
        key = (dim, (x, y, z))
        cached = self.container_nodes_pool.get(key) if enable_cache else None
        if cached is not None and cached.inited:
            return cached
        walked = exists if exists is not None else set()  # type: set[PosData]
        for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
            if cached is not None and facing not in cached.uninited_faces:
                continue
            next_pos = (x + dx, y + dy, z + dz)
            if next_pos in walked or (enable_cache and next_pos in self.nodes_pool.get(dim, {})):
                continue
            network = self.get_and_init_network(dim, next_pos, walked)
            if network is not None:
                self.apply_network_to_pool(network)

        # 后一个面发现的管线可能接管前一个面，六面必须取自重建完成后的索引。
        input_networks = {}  # type: dict[int, _NT | None]
        output_networks = {}  # type: dict[int, _NT | None]
        for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
            ap = self.access_points_pool.get((dim, x + dx, y + dy, z + dz, OPPOSITE_FACING[facing]))
            network = ap.get_bounded_network() if ap is not None else None
            input_networks[facing] = network if network is not None and ap in network.group_inputs else None
            output_networks[facing] = network if network is not None and ap in network.group_outputs else None
        new_cnode = self.container_nodes_pool[key] = ContainerNode(input_networks, output_networks)
        return new_cnode

    def GetNetworkByTransmitter(
        self, dim, x, y, z, cacher=None, disable_cache=False, force_use_cached=False
    ):
        # type: (int, int, int, int, set[PosData] | None, bool, bool) -> _NT | None
        if not disable_cache:
            network = self.nodes_pool.get(dim, {}).get((x, y, z))
            if network is not None:
                return network
        if force_use_cached:
            return None
        return self.get_and_init_network(dim, (x, y, z), cacher)

    def SetAccessPointIOMode(self, access_point, io_mode):
        # type: (_APT, int) -> bool
        """
        设置接入点的传输模式。

        Args:
            access_point (_APT): 接入点
            io_mode (int): 传输模式

        Returns:
            bool: 是否设置成功
        """
        network = access_point.get_bounded_network()
        if not isinstance(network, self.network_cls) or network not in self.networks_pool:
            return False
        if io_mode not in (AP_MODE_INPUT, AP_MODE_OUTPUT):
            return False
        # 集合真的变了才通知机器: EnergyCube / RFRepeaterPlant 会每 tick 幂等地
        # 重设同一个模式, 不加这个判断会让相关机器每 tick 失效一次
        changed = (
            access_point in network.group_outputs
            if io_mode == AP_MODE_INPUT
            else access_point in network.group_inputs
        )
        cnode = self.GetContainerNode(network.dim, *access_point.target_pos)
        if network not in self.networks_pool:
            return False
        if io_mode == AP_MODE_INPUT:
            cnode.set_face(
                OPPOSITE_FACING[access_point.access_facing], AP_MODE_OUTPUT, None
            )
            network.group_outputs.discard(access_point)
            network.group_inputs.add(access_point)
            cnode.set_face(
                OPPOSITE_FACING[access_point.access_facing], AP_MODE_INPUT, network
            )
        else:
            cnode.set_face(
                OPPOSITE_FACING[access_point.access_facing], AP_MODE_INPUT, None
            )
            network.group_inputs.discard(access_point)
            network.group_outputs.add(access_point)
            cnode.set_face(
                OPPOSITE_FACING[access_point.access_facing], AP_MODE_OUTPUT, network
            )
        self.access_points_pool[
            (
                network.dim,
                access_point.x,
                access_point.y,
                access_point.z,
                access_point.access_facing,
            )
        ] = access_point
        if changed:
            network.invalidate_sorted_access_points()
            self.invalidate_network_machines(network)
        return True

    def transmitter_can_connect(self, block_name, other_block_name):
        # type: (str, str) -> bool
        """
        两个传输管线方块是否能够连接。

        Args:
            block_name (str): 方块 ID
            other_block_name (str): 另一个方块的 ID

        Returns:
            _type_: _description_
        """
        return (
            self.transmitter_check_func(block_name) and block_name == other_block_name
        )

    def transmittable_block_check_func(self, name, dim=None, pos=None, face=None):
        if name in self.blocked_block_names:
            return False
        if self.native_block_check(name, dim, pos):
            return (
                face is None
                or self.native_face_check is None
                or self.native_face_check(name, dim, pos, face)
            )
        if self.transfer_capability and name != "minecraft:air":
            from ... import transferlib
            return transferlib.has_port(self.transfer_capability, dim, pos, face)
        return False

    def is_blocked_target(self, dim, pos):
        # type: (int, PosData) -> bool
        "同时约束旧接入点和绕过原生容器判断的外部端口。"
        if not self.blocked_block_names:
            return False
        from ...machinery.core.pool import GetLoadedMachine

        machine = GetLoadedMachine(dim, *pos)
        if machine is not None:
            return machine.block_name in self.blocked_block_names
        name = (GetBlockInfoComp().GetBlockNew(pos, dim) or {}).get("name")
        return name in self.blocked_block_names

    def discover_energy_faces(self, dim, xyz):
        """Adopt each previously unknown external FE face once, including old saves."""
        from ... import transferlib
        if self.transfer_capability != "radium:energy" or transferlib.api is None:
            return False
        data = GetBlockEntityDataComp().GetBlockEntityData(dim, xyz)
        if data is None:
            return False
        known = dict(data["radium_energy_faces"] or {})
        block_state_comp = GetBlockStateComp()
        block_info_comp = GetBlockInfoComp()
        states = block_state_comp.GetBlockStates(xyz, dim)
        if states is None:
            return False
        found = False
        for face, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
            pos = (xyz[0] + dx, xyz[1] + dy, xyz[2] + dz)
            name = (block_info_comp.GetBlockNew(pos, dim) or {}).get("name")
            side = FACING_EN[face]
            if (not name or name == "minecraft:air" or known.get(side) == name
                    or self.native_block_check(name, dim, pos)
                    or not transferlib.has_port("radium:energy", dim, pos, OPPOSITE_FACING[face])):
                continue
            states["skybluetech:connection_" + side] = True
            known[side] = name
            found = True
        if found and block_state_comp.SetBlockStates(xyz, states, dim):
            data["radium_energy_faces"] = known
            return True
        return False

    def refresh_transfer_ports(self, capability):
        from ... import transferlib
        blocks = GetBlockInfoComp()
        for network in list(self.networks_pool):
            if network not in self.networks_pool:
                continue
            changed = False
            for x, y, z in network.nodes:
                if capability == "radium:energy":
                    changed = self.discover_energy_faces(network.dim, (x, y, z)) or changed
                    continue
                for face, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
                    pos = (x + dx, y + dy, z + dz)
                    name = (blocks.GetBlockNew(pos, network.dim) or {}).get("name")
                    if (not name or name == "minecraft:air" or name in self.blocked_block_names
                            or self.native_block_check(name, network.dim, pos)
                            or not transferlib.has_port(capability, network.dim, pos, OPPOSITE_FACING[face])):
                        continue
                    self.connect_around_placed(network.dim, pos[0], pos[1], pos[2], name)
                    changed = True
            if changed:
                self.delete_network(network)
                rebuilt = self.GetNetworkByTransmitter(network.dim, x, y, z, disable_cache=True)
                if rebuilt is not None:
                    self.apply_network_to_pool(rebuilt)

    def can_connect(self, dim, block_name, block_pos, other_block_name, other_pos):
        # type: (int, str, tuple[int, int, int], str, tuple[int, int, int]) -> bool
        return (
            self.transmitter_can_connect(block_name, other_block_name)
            or (
                self.transmitter_check_func(other_block_name)
                and self.transmittable_block_check_func(block_name, dim, block_pos,
                    DXYZ_FACING[tuple(b-a for a, b in zip(block_pos, other_pos))])
            )
            or (
                self.transmitter_check_func(block_name)
                and self.transmittable_block_check_func(other_block_name, dim, other_pos,
                    DXYZ_FACING[tuple(a-b for a, b in zip(block_pos, other_pos))])
            )
        )

    def bfs_find_connections(
        self,
        dim,  # type: int
        start,  # type: PosData
        walked=None,  # type: set[PosData] | None
    ):
        # type: (...) -> _NT | None
        if walked is not None and start in walked:
            return None

        block_info_comp = GetBlockInfoComp()
        block_state_comp = GetBlockStateComp()
        start_bname = (block_info_comp.GetBlockNew(start, dim) or {}).get("name")
        if start_bname is None:
            return None
        if not self.transmitter_check_func(start_bname):  # 确保 start 一定是管道 !!!
            return None

        output_nodes = set()  # type: set[_APT]
        input_nodes = set()  # type: set[_APT]
        if walked is None:
            walked = set()
        walked.add(start)
        nodes = set()  # type: set[PosData]

        first_transmitter_name = start_bname

        queue = deque([(start, block_state_comp.GetBlockStates(start, dim) or {})])
        while queue:
            current, block_states = queue.popleft()
            cx, cy, cz = current

            _i = set()  # type: set[_APT]
            _o = set()  # type: set[_APT]
            for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
                if not block_states.get(
                    "skybluetech:connection_" + FACING_EN[facing], False
                ):
                    # 连接只在放置 / 拆除方块时改变: 这一面没有连接记录就不走,
                    # 未连接的面也不必再读邻居方块
                    continue
                xyz = (cx + dx, cy + dy, cz + dz)
                block_name = (block_info_comp.GetBlockNew(xyz, dim) or {}).get("name")
                if block_name is None:
                    continue
                elif self.transmitter_check_func(block_name):
                    if first_transmitter_name != block_name:
                        # 不同等级的管道无法并用
                        continue
                    if xyz in walked:
                        continue
                    # 两段管线和扳手操作一样，要求双方都有连接记录。单侧
                    # 残留的连接不能让网络随搜索起点改变，也不补写另一侧。
                    neighbor_states = block_state_comp.GetBlockStates(xyz, dim) or {}
                    reverse = "skybluetech:connection_" + FACING_EN[OPPOSITE_FACING[facing]]
                    if not neighbor_states.get(reverse, False):
                        continue
                    walked.add(xyz)
                    queue.append((xyz, neighbor_states))
                    continue
                elif self.transmittable_block_check_func(block_name, dim, xyz, OPPOSITE_FACING[facing]):
                    custom_provider_checker = self.provider_check_func
                    custom_accepter_checker = self.accepter_check_func
                    if (
                        custom_provider_checker is not None
                        and custom_accepter_checker is not None
                    ):
                        posdata = xyz + (OPPOSITE_FACING[facing],)
                        mode = 0
                        if custom_accepter_checker(block_name, dim, posdata):
                            mode |= AP_MODE_INPUT
                        if custom_provider_checker(block_name, dim, posdata):
                            mode |= AP_MODE_OUTPUT
                        if mode == 0:
                            continue
                        ap = self.access_point_cls(dim, cx, cy, cz, facing, mode)
                        if mode & AP_MODE_INPUT:
                            _i.add(ap)
                        if mode & AP_MODE_OUTPUT:
                            _o.add(ap)
                    else:
                        dir_name = FACING_EN[facing]
                        if block_states.get("skybluetech:cable_io_" + dir_name, False):
                            _o.add(
                                self.access_point_cls(
                                    dim, cx, cy, cz, facing, AP_MODE_OUTPUT
                                )
                            )
                        else:
                            _i.add(
                                self.access_point_cls(
                                    dim, cx, cy, cz, facing, AP_MODE_INPUT
                                )
                            )
            input_nodes |= _i
            output_nodes |= _o
            nodes.add(current)
        if first_transmitter_name is None:
            raise ValueError("No transmitter found")
        return self.network_cls(
            dim,
            input_nodes,
            output_nodes,
            nodes,
            first_transmitter_name,
        )

    def get_and_init_network(
        self,
        dim,  # type: int
        start,  # type: PosData
        exists=None,  # type: set[PosData] | None
    ):  # -> Any:
        # type: (...) -> _NT | None
        """
        在管道位置获取并初始化传输网络。

        Args:
            dim (int): 维度 ID
            start (tuple[int, int, int]): 开始坐标
            exists (set, optional): 用于缓存路径点的set

        Returns:
            TransmitterNetwork (optional): 传输网络
        """
        walked = exists if exists is not None else set()
        network = self.bfs_find_connections(dim, start, walked)
        if network is None:
            return None
        pending = set()
        self._register_network(network, walked, pending)
        # 区块分批加载或切断管线时，新网络可能只覆盖旧网络的一部分。
        # 按实际连接重建余下的分支；已遍历的节点不能再次被接管。
        while pending:
            pos = pending.pop()
            if pos in walked or pos in self.nodes_pool[dim]:
                continue
            branch = self.bfs_find_connections(dim, pos, walked)
            if branch is not None:
                self._register_network(branch, walked, pending)
                self.apply_network_to_pool(branch)
        return network

    def _register_network(self, network, walked, pending):
        # type: (_NT, set[PosData], set[PosData]) -> None
        dim = network.dim
        dim_datas = self.nodes_pool.setdefault(dim, WeakValueDictionary())
        # BFS 可能跨过多个已加载的区块。只覆盖坐标索引会让旧网络继续
        # 留在调度集合中，对同一批机器重复供电和搬运。
        replaced = set(dim_datas.get(node) for node in network.nodes)
        replaced.discard(None)
        for old in replaced:
            pending.update(old._nodes_to_discard.difference(walked))
            self.delete_network(old)
        if replaced:
            # 流体网络的构造早于旧网络的最后一次保存，按新锚点重读。
            load_network_data = getattr(network, "load_network_data", None)
            if load_network_data is not None:
                load_network_data()
        self.networks_pool.add(network)
        if getattr(network, "_tick_phase", None) is None:
            network._tick_phase = self._phase_cursor % 5
            self._phase_cursor += 1
        for node in network.nodes:
            dim_datas[node] = network
        all_aps = network.group_inputs | network.group_outputs  # type: set[_APT]
        for ap in all_aps:
            self.access_points_pool[
                (network.dim, ap.x, ap.y, ap.z, ap.access_facing)
            ] = ap

    def clean_nearby_network(self, dim, x, y, z):
        # type: (int, int, int, int) -> None
        """
        清理一个容器附近的所有传输网络。
        一般是容器消失时调用的。

        Args:
            dim (int): 维度 ID
            x (int): x
            y (int): y
            z (int): z
        """
        self.container_nodes_pool.pop((dim, (x, y, z)), None)
        for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
            opposite_facing = OPPOSITE_FACING[facing]
            ax, ay, az = x + dx, y + dy, z + dz
            ap = self.access_points_pool.pop((dim, ax, ay, az, opposite_facing), None)
            if ap is not None:
                bound_network = ap.get_bounded_network()  # type: _NT | None
                if bound_network is not None:
                    bound_network.group_inputs.discard(ap)
                    bound_network.group_outputs.discard(ap)
                    bound_network.invalidate_sorted_access_points()
                    self.invalidate_network_machines(bound_network)
                else:
                    print(
                        "[ERROR] Transmitter access point {} bound network None".format((
                            dim,
                            x,
                            y,
                            z,
                            facing,
                        ))
                    )

    def invalidate_network_machines(self, network):
        # type: (_NT) -> None
        """
        网络拓扑或接入点发生变化后, 让其接入的所有机器丢弃缓存数据。

        网络重建会换掉全部接入点对象, 但机器只收到邻居方块级别的失效, 感知不到
        这些变化, 因此这里主动通知。请求会合并到本 tick 结束后统一派发, 且只打
        脏标记, 实际重建由机器下一 tick 惰性完成。
        """
        from ...machinery.core.pool import InvalidateMachineCachesLater

        InvalidateMachineCachesLater(
            network.dim,
            (ap.target_pos for ap in network.group_inputs | network.group_outputs),
        )

    def delete_network(self, network):
        # type: (_NT) -> None
        "完全清除一个网络。"
        if network not in self.networks_pool:
            return
        owners = self.nodes_pool.get(network.dim, {})
        save_network_data = getattr(network, "save_network_data", None)
        if save_network_data is not None:
            # 过期网络不得把旧缓冲写回已由其他网络接管的存储点。
            store_node = getattr(network, "get_data_store_node", None)
            if store_node is None or owners.get(store_node()) is network:
                save_network_data()
        self.invalidate_network_machines(network)
        all_aps = network.group_inputs | network.group_outputs  # type: set[_APT]
        for ap in all_aps:
            key = (network.dim, ap.x, ap.y, ap.z, ap.access_facing)
            if self.access_points_pool.get(key) is ap:
                del self.access_points_pool[key]
            cnode = self.container_nodes_pool.get((network.dim, ap.target_pos))
            if cnode is None:
                continue
            face = OPPOSITE_FACING[ap.access_facing]
            if cnode.inputs.get(face) is network:
                cnode.set_face(face, AP_MODE_INPUT, None)
            if cnode.outputs.get(face) is network:
                cnode.set_face(face, AP_MODE_OUTPUT, None)
            if cnode.all_empty():
                self.container_nodes_pool.pop((network.dim, ap.target_pos), None)
        for node in network.nodes:
            if owners.get(node) is network:
                del owners[node]
        self.networks_pool.discard(network)

    def _get_batch_removed_nodes(self):
        nodes = getattr(self, "_batch_removed_nodes", None)
        if nodes is None:
            nodes = set()
            self._batch_removed_nodes = nodes
        return nodes

    def mark_batch_removed(self, dim, positions):
        # type: (int, typing.Iterable[tuple[int, int, int]]) -> None
        "标记由动态结构等批量移除的坐标，避免同网多根管线同 tick 移除时重复报空网错误。"
        batch_nodes = self._get_batch_removed_nodes()
        for pos in positions:
            batch_nodes.add((dim, (int(pos[0]), int(pos[1]), int(pos[2]))))

    def on_block_restored(self, dim, x, y, z, block_name):
        # type: (int, int, int, int, str) -> None
        "供脚本（如动态结构落格）通过 SetBlockNew 放回方块后主动同步管线连接与网络。"
        self._get_batch_removed_nodes().discard((dim, (x, y, z)))
        if self.transmitter_check_func(block_name):
            states = {}  # type: dict[str, bool]
            for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
                neighbor_pos = (x + dx, y + dy, z + dz)
                old_network = self.GetNetworkByTransmitter(
                    dim,
                    x + dx,
                    y + dy,
                    z + dz,
                    force_use_cached=True,
                )
                if old_network is not None:
                    self.delete_network(old_network)
                facing_en = FACING_EN[facing]
                facing_key = "skybluetech:connection_" + facing_en
                bname = (GetBlockInfoComp().GetBlockNew(
                    neighbor_pos, dim,
                ) or {}).get("name")
                if bname is None:
                    states[facing_key] = False
                    continue
                if bname == block_name:
                    states[facing_key] = True
                    continue
                states[facing_key] = self.transmittable_block_check_func(
                    bname, dim, neighbor_pos, OPPOSITE_FACING[facing],
                )
                if states[facing_key] and self.extract_on_place_func is not None:
                    states["skybluetech:cable_io_" + facing_en] = self.extract_on_place_func(bname)
            block_state_comp = GetBlockStateComp()
            _block_states = block_state_comp.GetBlockStates((x, y, z), dim)
            if _block_states is not None:
                _block_states.update(states)
                block_state_comp.SetBlockStates((x, y, z), _block_states, dim)
            self.connect_around_placed(dim, x, y, z, block_name)
            network = self.GetNetworkByTransmitter(dim, x, y, z, disable_cache=True)
            if network is not None:
                self.apply_network_to_pool(network)
        elif self.transmittable_block_check_func(block_name, dim, (x, y, z)):
            self.connect_around_placed(dim, x, y, z, block_name)
            ExecLater(
                0,
                lambda: self.on_transmittable_block_placed_later(dim, x, y, z),
            )
            self.clean_container_networks(dim, x, y, z, on_block_placed=True)

    def clean_node(self, dim, x, y, z):
        """
        清理一个管线节点的数据。

        Args:
            dim (int): 维度 ID
            x (int): x
            y (int): y
            z (int): z
        """
        batch_key = (dim, (x, y, z))
        batch_nodes = self._get_batch_removed_nodes()
        is_batch = batch_key in batch_nodes
        batch_nodes.discard(batch_key)
        network = self.nodes_pool.get(dim, {}).get((x, y, z), None)
        if network is None:
            network = self.GetNetworkByTransmitter(dim, x, y, z, force_use_cached=True)
        if network is not None:
            self.delete_network(network)
        elif not is_batch:
            print("[Error] can't delete network by transmitter", (x, y, z))
        tmp_set = set()
        for dx, dy, dz in DXYZ_FACING:
            network = self.GetNetworkByTransmitter(
                dim, x + dx, y + dy, z + dz, cacher=tmp_set, disable_cache=True
            )
            if network is not None:
                self.apply_network_to_pool(network)

    def clean_container_networks(self, dim, x, y, z, on_block_placed=False):
        # type: (int, int, int, int, bool) -> None
        """
        清理一个容器周围的网络数据。

        Args:
            dim (int): 维度 ID
            x (int): x
            y (int): y
            z (int): z
        """
        for dx, dy, dz in DXYZ_FACING:
            network = self.GetNetworkByTransmitter(
                dim, x + dx, y + dy, z + dz, force_use_cached=True
            )
            if network is not None:
                self.delete_network(network)
        tmp_set = set()
        self.GetContainerNode(dim, x, y, z, tmp_set, enable_cache=False)

    def refresh_transmitter_connections(self, dim, x, y, z, block_name=None):
        # type: (int, int, int, int, str | None) -> None
        """
        按当前邻居方块清理管线方块上已经失效的连接状态。

        连接只在放置 / 拆除方块时建立, 这里只清不补: 尚未建立过的连接和玩家
        手动切断过的连接都不会被自动接回来 (管线连接一旦误写就无法自愈)。
        区块边缘加载顺序不稳定时, 邻区块方块可能晚一点才可读取, 因此只处理
        所在区块已加载完成的邻居。
        """
        chunk_source_comp = GetChunkSourceComp()
        block_info_comp = GetBlockInfoComp()
        block_state_comp = GetBlockStateComp()
        if not chunk_source_comp.CheckChunkState(dim, (x, y, z)):
            return
        if block_name is None:
            block_name = (block_info_comp.GetBlockNew(
                (x, y, z),
                dim,
            ) or {}).get("name")
        if block_name is None or not self.transmitter_check_func(block_name):
            return
        states = {}  # type: dict[str, bool]
        current_states = block_state_comp.GetBlockStates((x, y, z), dim) or {}
        for dx, dy, dz in NEIGHBOR_BLOCKS_ENUM:
            facing_key = (
                "skybluetech:connection_" + FACING_EN[DXYZ_FACING[(dx, dy, dz)]]
            )
            if not current_states.get(facing_key, False):
                # 这一面本来就没有连接记录, 不在此处补连
                continue
            neighbor_pos = (x + dx, y + dy, z + dz)
            if not chunk_source_comp.CheckChunkState(dim, neighbor_pos):
                continue
            neighbor_name = (block_info_comp.GetBlockNew(
                neighbor_pos,
                dim,
            ) or {}).get("name")
            if neighbor_name is not None and self.can_connect(
                dim, block_name, (x, y, z), neighbor_name, neighbor_pos
            ):
                continue
            # 邻居方块已不存在或不再可连接, 清除这一面的连接记录
            states[facing_key] = False
        if states:
            _block_states = block_state_comp.GetBlockStates((x, y, z), dim)
            if _block_states is not None:
                _block_states.update(states)
                block_state_comp.SetBlockStates((x, y, z), _block_states, dim)

    def refresh_nearby_transmitter_connections(self, dim, x, y, z, checked=None):
        # type: (int, int, int, int, set[PosData] | None) -> None
        block_info_comp = GetBlockInfoComp()
        for dx, dy, dz in NEIGHBOR_BLOCKS_ENUM:
            tx, ty, tz = x + dx, y + dy, z + dz
            if checked is not None:
                if (tx, ty, tz) in checked:
                    continue
                checked.add((tx, ty, tz))
            block_name = (block_info_comp.GetBlockNew(
                (tx, ty, tz),
                dim,
            ) or {}).get("name")
            if block_name is not None and self.transmitter_check_func(block_name):
                self.refresh_transmitter_connections(dim, tx, ty, tz, block_name)

    def refresh_machine_socket(self, dim, machine_pos, neighbor_pos):
        # type: (int, tuple[int, int, int], tuple[int, int, int]) -> bool
        """
        重刷机器朝向某个邻居的插座模型状态。

        机器一侧的插座与管线一侧的连接是各画一半, 管线放置 / 拆除 / 被扳手
        切断或恢复后都要调用, 让机器一侧的插座跟着显示或收起。
        """
        # 延迟导入: 机器侧模块会导入本模块, 模块级互相导入会形成循环
        from ...machinery.utils.transmitter_conn import (
            refresh_machine_socket as _refresh_machine_socket,
        )

        return _refresh_machine_socket(dim, machine_pos, neighbor_pos)

    def connect_around_placed(self, dim, x, y, z, block_name):
        # type: (int, int, int, int, str) -> None
        """
        方块放置后, 建立它与四周管线之间的连接。

        连接只在放置 / 拆除方块时改变, 所以这里是"建立连接"的入口:
        两个管道的连接状态两边各记一半, 必须对称写入; 机器一侧的插座模型
        跟随管线一侧的连接状态, 由 refresh_machine_socket 刷新。
        """
        is_transmitter = self.transmitter_check_func(block_name)
        block_info_comp = GetBlockInfoComp()
        block_state_comp = GetBlockStateComp()
        for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
            neighbor_pos = (x + dx, y + dy, z + dz)
            neighbor_name = (block_info_comp.GetBlockNew(
                neighbor_pos,
                dim,
            ) or {}).get("name")
            if neighbor_name is None:
                continue
            if self.transmitter_check_func(neighbor_name):
                if not self.can_connect(
                    dim, block_name, (x, y, z), neighbor_name, neighbor_pos
                ):
                    # 不同等级的管道无法互相连接
                    continue
                key = "skybluetech:connection_" + FACING_EN[OPPOSITE_FACING[facing]]
                neighbor_states = block_state_comp.GetBlockStates(
                    neighbor_pos,
                    dim,
                ) or {}
                if not neighbor_states.get(key, False):
                    # 相邻管道朝向本方块的那一面也要点亮, 两侧的连接状态必须对称
                    _block_states = block_state_comp.GetBlockStates(neighbor_pos, dim)
                    if _block_states is not None:
                        _block_states.update({key: True})
                        block_state_comp.SetBlockStates(
                            neighbor_pos,
                            _block_states,
                            dim,
                        )
                if not is_transmitter:
                    # 机器自身朝向该管道的插座模型: 放置事件与机器放置事件谁先
                    # 谁后不确定, 机器一侧的模型统一在这里再刷一次
                    self.refresh_machine_socket(dim, (x, y, z), neighbor_pos)
            elif self.transmittable_block_check_func(neighbor_name, dim, neighbor_pos):
                # 机器一侧的插座模型
                self.refresh_machine_socket(dim, neighbor_pos, (x, y, z))

    def disconnect_around_removed(self, dim, x, y, z, block_name):
        # type: (int, int, int, int, str) -> None
        """
        方块(管道或机器)被拆除后, 断开四周管线朝向它的连接。

        被拆除方块的位置已经空了, 只处理邻居一侧: 管道清掉连接记录与 IO 模式,
        机器清掉朝向该面的插座模型。
        """
        block_info_comp = GetBlockInfoComp()
        block_state_comp = GetBlockStateComp()
        for facing, (dx, dy, dz) in enumerate(NEIGHBOR_BLOCKS_ENUM):
            neighbor_pos = (x + dx, y + dy, z + dz)
            neighbor_name = (block_info_comp.GetBlockNew(
                neighbor_pos,
                dim,
            ) or {}).get("name")
            if neighbor_name is None:
                continue
            if self.transmitter_check_func(neighbor_name):
                if self.transmitter_check_func(block_name) and (
                    block_name != neighbor_name
                ):
                    # 不同等级的管道本来就不会互相连接
                    continue
                opposite_en = FACING_EN[OPPOSITE_FACING[facing]]
                neighbor_states = block_state_comp.GetBlockStates(
                    neighbor_pos,
                    dim,
                ) or {}
                if not neighbor_states.get(
                    "skybluetech:connection_" + opposite_en, False
                ):
                    continue
                new_states = {"skybluetech:connection_" + opposite_en: False}
                io_key = "skybluetech:cable_io_" + opposite_en
                if io_key in neighbor_states:
                    # 只有物品管道声明了 IO 模式状态, 别给其他管线写不存在的键
                    new_states[io_key] = False
                _block_states = block_state_comp.GetBlockStates(neighbor_pos, dim)
                if _block_states is not None:
                    _block_states.update(new_states)
                    block_state_comp.SetBlockStates(neighbor_pos, _block_states, dim)
            elif self.transmittable_block_check_func(neighbor_name, dim, neighbor_pos):
                # 机器一侧的插座模型: 管线没了, 插座也要收回去
                self.refresh_machine_socket(dim, neighbor_pos, (x, y, z))

    def refresh_loaded_block_entities(self, dim, block_entities):
        # type: (int, list[dict]) -> None
        transmitters = []
        containers = []
        for entry in block_entities:
            pos = (entry["posX"], entry["posY"], entry["posZ"])
            name = entry["blockName"]
            if self.transmitter_check_func(name):
                self.discover_energy_faces(dim, pos)
                self.refresh_transmitter_connections(dim, pos[0], pos[1], pos[2], name)
                transmitters.append(pos)
            if self.transmittable_block_check_func(name, dim, pos):
                containers.append(pos)

        # 整批连接状态先清理完再搜索。相邻机器常共用同一条管线，
        # 区块内的每个邻居只检查一次，避免顺序不同产生过期接入点。
        checked = set(transmitters)
        for x, y, z in transmitters + containers:
            self.refresh_nearby_transmitter_connections(dim, x, y, z, checked)

        rebuilt_nodes = set()  # type: set[PosData]
        for pos in transmitters:
            if pos in rebuilt_nodes:
                continue
            network = self.get_and_init_network(dim, pos, rebuilt_nodes)
            if network is not None:
                self.apply_network_to_pool(network)

        # 强制刷新六面，但沿用本批的遍历记录。区块外接入的网络仍会
        # 首次重建，不能为每台容器各拆建一次整张网络。
        for x, y, z in containers:
            self.GetContainerNode(dim, x, y, z, rebuilt_nodes, enable_cache=False)

    def apply_network_to_pool(self, network):
        # type: (_NT) -> None
        input_aps = network.group_inputs  # type: set[_APT]
        output_aps = network.group_outputs  # type: set[_APT]
        for ap in input_aps:
            self.container_nodes_pool.setdefault(
                (network.dim, ap.target_pos), ContainerNode()
            ).set_face(OPPOSITE_FACING[ap.access_facing], ap.io_mode, network)
        for ap in output_aps:
            self.container_nodes_pool.setdefault(
                (network.dim, ap.target_pos), ContainerNode()
            ).set_face(OPPOSITE_FACING[ap.access_facing], ap.io_mode, network)

    def _claim_placed_once(self, dim, x, y, z, block_name):
        # type: (int, int, int, int, str) -> bool
        "同 tick 内对同一坐标同名方块的放置事件去重（避免手放自定义方块实体双触发）。"
        tick = getattr(self, "_tick_counter", 0)
        if getattr(self, "_placed_dedup_tick", -1) != tick:
            self._placed_dedup_tick = tick
            self._placed_dedup = set()
        key = (dim, x, y, z, block_name)
        if key in self._placed_dedup:
            return False
        self._placed_dedup.add(key)
        return True

    def _clear_placed_dedup(self, dim, x, y, z, block_name):
        dedup = getattr(self, "_placed_dedup", None)
        if dedup:
            dedup.discard((dim, x, y, z, block_name))

    @EventListenerService.Listen(ServerPlaceBlockEntityEvent, priority=-1)
    def onBlockEntityPlaced(self, event):
        # type: (ServerPlaceBlockEntityEvent) -> None
        if not self._claim_placed_once(
            event.dimension, event.posX, event.posY, event.posZ, event.blockName
        ):
            return
        self.on_block_restored(
            event.dimension, event.posX, event.posY, event.posZ, event.blockName
        )

    @EventListenerService.Listen(EntityPlaceBlockAfterServerEvent)
    def onBlockPlaced(self, event):
        # type: (EntityPlaceBlockAfterServerEvent) -> None
        # 自定义管线与自定义机器均由 ServerPlaceBlockEntityEvent 统一处理；
        # 此处为原版容器（箱子/漏斗/熔炉等非自定义方块实体）提供兜底，并做同 tick 去重。
        if not self._claim_placed_once(
            event.dimensionId, event.x, event.y, event.z, event.fullName
        ):
            return
        self.on_block_restored(
            event.dimensionId, event.x, event.y, event.z, event.fullName
        )

    @EventListenerService.Listen(BlockNeighborChangedServerEvent)
    def onNeighbourBlockChanged(self, event):
        # type: (BlockNeighborChangedServerEvent) -> None
        if event.fromBlockName == event.toBlockName:
            return
        if not self.transmitter_check_func(event.blockName):
            return
        dxyz = (
            event.neighborPosX - event.posX,
            event.neighborPosY - event.posY,
            event.neighborPosZ - event.posZ,
        )
        facing_en = FACING_EN[DXYZ_FACING[dxyz]]
        facing_key = "skybluetech:connection_" + facing_en
        # 连接只在放置 / 拆除方块时建立, 这里不自动补连, 只清理已经失效的连接
        block_state_comp = GetBlockStateComp()
        current_states = block_state_comp.GetBlockStates(
            (event.posX, event.posY, event.posZ),
            event.dimensionId,
        ) or {}
        if not current_states.get(facing_key, False):
            return
        neighbor_pos = (
            event.neighborPosX,
            event.neighborPosY,
            event.neighborPosZ,
        )
        neighbor_name = (GetBlockInfoComp().GetBlockNew(
            neighbor_pos,
            event.dimensionId,
        ) or {}).get("name")
        if neighbor_name is not None and self.can_connect(
            event.dimensionId,
            event.blockName,
            (event.posX, event.posY, event.posZ),
            neighbor_name,
            neighbor_pos,
        ):
            return
        # 邻居方块已消失或不再可连接: 清除连接记录与 IO 模式
        new_states = {facing_key: False}
        io_key = "skybluetech:cable_io_" + facing_en
        if io_key in current_states:
            # 只有物品管道声明了 IO 模式状态, 别给其他管线写不存在的键
            new_states[io_key] = False
        _block_states = block_state_comp.GetBlockStates(
            (event.posX, event.posY, event.posZ),
            event.dimensionId,
        )
        if _block_states is not None:
            _block_states.update(new_states)
            block_state_comp.SetBlockStates(
                (event.posX, event.posY, event.posZ),
                _block_states,
                event.dimensionId,
            )

    @EventListenerService.Listen(BlockRemoveServerEvent)
    @Delay(0)  # 等待下一 tick, 此时才能保证此处方块为空
    def onBlockRemoved(self, event):
        # type: (BlockRemoveServerEvent) ->  None
        self._clear_placed_dedup(event.dimension, event.x, event.y, event.z, event.fullName)
        # NOTE: BlockRemove 的同步回调期间该位置仍读到原方块 (便于最后一刻读取
        # 方块数据), 因此清理必须延迟到下一 tick; 但玩家可能在这 1t 内原地重放
        # 同类方块 (快速拆+放), 此时放置事件已经完成了正确的清理与重建, 若不加
        # 校验直接清理, 会把刚建好的接入点从活网络中永久误删 (2026-07 实证)。
        # 所以延迟处理时必须先确认该处现状: 仍是同类方块则跳过, 交给放置事件。
        current = (GetBlockInfoComp().GetBlockNew(
            (event.x, event.y, event.z),
            event.dimension,
        ) or {}).get("name")
        # 被移除方块已不存在, 只能按名称判断; 但新连接规则按容器大小判断,
        # 因此同时以该位置是否存在容器节点缓存为准, 避免漏掉按名称无法识别的容器
        has_container_node = (event.dimension, (event.x, event.y, event.z)) in self.container_nodes_pool
        if has_container_node or self.transmittable_block_check_func(event.fullName, event.dimension, (event.x, event.y, event.z)):
            # 是容器
            if current is None or not self.transmittable_block_check_func(
                current, event.dimension, (event.x, event.y, event.z)
            ):
                # 先断开四周管线朝向它的连接与插座模型, 再清容器网络
                self.disconnect_around_removed(
                    event.dimension, event.x, event.y, event.z, event.fullName
                )
                self.clean_nearby_network(event.dimension, event.x, event.y, event.z)
        if self.transmitter_check_func(event.fullName):
            # 是管道
            if current is None or not self.transmitter_check_func(current):
                # 相邻同名管道朝向它的面要清掉, 免得手臂指着空气
                self.disconnect_around_removed(
                    event.dimension, event.x, event.y, event.z, event.fullName
                )
                self.clean_node(event.dimension, event.x, event.y, event.z)

    @EventListenerService.Listen(ChunkLoadedServerEvent)
    @Delay(1)  # 我也不知道为什么, 过早检测管道会导致区块边缘的一些容器方块检测为空气
    def onChunkLoaded(self, event):
        # type: (ChunkLoadedServerEvent) -> None
        self.refresh_loaded_block_entities(event.dimension, event.blockEntities)

    @EventListenerService.Listen(ChunkAcquireDiscardedServerEvent)
    def onChunkUnloaded(self, event):
        # type: (ChunkAcquireDiscardedServerEvent) -> None
        for block_entity_posdata in event.blockEntities:
            x = block_entity_posdata["posX"]
            y = block_entity_posdata["posY"]
            z = block_entity_posdata["posZ"]
            blockName = block_entity_posdata["blockName"]
            if self.transmitter_check_func(blockName):
                network = self.GetNetworkByTransmitter(
                    event.dimension, x, y, z, force_use_cached=True
                )
                if network is not None:
                    # 只需要直接 discard 即可, 不需要考虑区块重新加载时再加回来
                    # 因为区块重新加载时会重新载入整个网络, 替换掉原来的
                    network._nodes_to_discard.discard((x, y, z))
                    if not network._nodes_to_discard:
                        self.delete_network(network)

    @EventListenerService.Listen(OnSimTickServerEvent)
    def onWorldTick(self, _):
        self._tick_counter += 1
        tick_mod = self._tick_counter % 5
        for network in list(self.networks_pool):
            if network not in self.networks_pool or not network.enabled:
                continue
            phase = getattr(network, "_tick_phase", None)
            if phase is None:
                phase = self._phase_cursor % 5
                self._phase_cursor += 1
                network._tick_phase = phase
            if phase != tick_mod:
                continue
            self.on_network_tick(network)
