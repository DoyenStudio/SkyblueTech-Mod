# coding=utf-8
from skybluetech_scripts.tooldelta.srv import GetBlockEntityDataComp

from skybluetech_scripts.tooldelta.extensions.typing import Generic, TypeVar
from skybluetech_scripts.skybluetech.common.misc.transmitter import TransmitterType
from ..constants import FACING_DXYZ

# TYPE_CHECKING
if 0 > 1:
    import typing

    PosData = typing.Tuple[int, int, int, int]
# TYPE_CHECKING END

_APT = TypeVar("_APT", bound="BaseAccessPoint")
_NT = TypeVar("_NT", bound="BaseNetwork")

AP_MODE_INPUT = 0b01
AP_MODE_OUTPUT = 0b10


class BaseNetwork(Generic[_APT]):
    # 网络表示一条管网, 所有可以直接连通的管道方块共属于一个网络。

    network_type = TransmitterType.UNKNOWN
    "类属性, 内置数字类型或附属 namespace:name 字符串；与检查器显示 ID 独立。"

    def __init__(self, dim, group_inputs, group_outputs, nodes, transmitter_id):
        # type: (int, set[_APT], set[_APT], set[tuple[int, int, int]], str) -> None
        self.dim = dim
        self.group_inputs = group_inputs
        self.group_outputs = group_outputs
        self.transmitter_id = transmitter_id
        self.transfer_speed = self.calc_transfer_speed(transmitter_id)
        self.nodes = nodes
        self.enabled = True
        self._nodes_to_discard = set(nodes)
        self._sorted_inputs = None  # type: tuple[_APT, ...] | None
        self._sorted_outputs = None  # type: tuple[_APT, ...] | None
        for _i in group_inputs | group_outputs:
            _i.bound_network(self)

    @classmethod
    def calc_transfer_speed(cls, block_name):
        # type: (str) -> int
        "覆写方法, 根据传入的管线方块 ID 返回传输速率"
        return 0

    @classmethod
    def calc_capacity(cls, block_name):
        # type: (str) -> int
        "覆写方法, 根据传入的管线方块 ID 返回容量"
        return 0

    def invalidate_sorted_access_points(self):
        # type: () -> None
        self._sorted_inputs = None
        self._sorted_outputs = None

    def get_input_access_points(self):
        # type: () -> tuple[_APT, ...]
        "获取网络中所有的输入型接入点, 按优先级从大到小排序"
        cached = self._sorted_inputs
        if cached is None or len(cached) != len(self.group_inputs):
            cached = tuple(
                sorted(
                    self.group_inputs,
                    key=lambda ap: ap.get_priority(),
                    reverse=True,
                )
            )
            self._sorted_inputs = cached
        return cached

    def get_output_access_points(self):
        # type: () -> tuple[_APT, ...]
        "获取网络中所有的输出型接入点, 按优先级从大到小排序"
        cached = self._sorted_outputs
        if cached is None or len(cached) != len(self.group_outputs):
            cached = tuple(
                sorted(
                    self.group_outputs,
                    key=lambda ap: ap.get_priority(),
                    reverse=True,
                )
            )
            self._sorted_outputs = cached
        return cached

    def flush_from(self, other):
        # type: (BaseNetwork) -> None
        self.group_inputs = other.group_inputs
        self.group_outputs = other.group_outputs
        self.invalidate_sorted_access_points()

    def __eq__(self, other):
        # type: (object) -> bool
        return self is other

    def __hash__(self):
        return id(self)

    def __repr__(self):
        return "BaseNetwork({}, {}, {})".format(
            self.dim, self.group_inputs, self.group_outputs
        )


class BaseAccessPoint(Generic[_NT]):
    # 接入点表示网络与容器连接的管网方块。
    # 接入点存储了管网接入容器的坐标, 接入口处方块接入到容器的朝向
    # 和接入点的接口模式 (0=存入, 1=抽取)。
    def __init__(self, dim, x, y, z, access_facing, io_mode):
        # type: (int, int, int, int, int, int) -> None
        """
        Args:
            access_facing (int): 接入朝向
            io_mode (int): 1: 输入, 0: 输出
        """
        if io_mode not in (-1, 1, 2, 3):
            raise ValueError("Unsupport {}".format(io_mode))
        self.dim = dim
        self.x = x
        self.y = y
        self.z = z
        self.access_facing = access_facing
        self.io_mode = io_mode
        dx, dy, dz = FACING_DXYZ[access_facing]
        self.target_pos = (x + dx, y + dy, z + dz)
        bdata = GetBlockEntityDataComp().GetBlockEntityData(
            self.dim,
            (self.x, self.y, self.z),
        )
        if bdata is None:
            raise Exception(
                "[ERROR] No block entity data at {}".format((self.x, self.y, self.z))
            )
        self.bdata = bdata
        self._bounded_network = None  # type: _NT | None
        self._load_settings()

    def bound_network(self, network):
        # type: (_NT) -> None
        self._bounded_network = network

    def get_bounded_network(self):
        # type: () -> _NT | None
        return self._bounded_network

    def _load_settings(self):
        settings_list = self._init_or_fix_settings()
        self.settings = settings_list[self.access_facing]

    def _init_or_fix_settings(self):
        settings_list = self.bdata["settings"]
        if settings_list is None:
            settings_list = [{}] * 6
            self.bdata["settings"] = settings_list
        if len(settings_list) < 6:
            settings_list += [{}] * (6 - len(settings_list))
            self.bdata["settings"] = settings_list
        return settings_list

    def _dump_settings(self):
        settings_list = self._init_or_fix_settings()
        settings_list[self.access_facing] = self.settings
        self.bdata["settings"] = settings_list

    def get_label(self):
        # type: () -> int
        return self.settings.get("label", 0)

    def set_label(self, label):
        # type: (int) -> None
        self.settings["label"] = label
        self._dump_settings()

    def get_priority(self):
        # type: () -> int
        return self.settings.get("priority", 0)

    def set_priority(self, priority):
        # type: (int) -> None
        self.settings["priority"] = priority
        self._dump_settings()
        if self._bounded_network is not None:
            self._bounded_network.invalidate_sorted_access_points()

    def __hash__(self):
        return hash((self.dim, self.x, self.y, self.z, self.access_facing))

    def __eq__(self, other):
        # type: (object) -> bool
        if not isinstance(other, self.__class__):
            return False
        return (
            self.dim == other.dim
            and self.x == other.x
            and self.y == other.y
            and self.z == other.z
            and self.access_facing == other.access_facing
        )

    def __repr__(self):
        return "BaseAP({}, {}, {}, {}, facing={}, io_mode={})".format(
            self.dim, self.x, self.y, self.z, self.access_facing, self.io_mode
        )


class ContainerNode(Generic[_NT]):
    # 容器节点表示与一个或多个管网连接的一个容器。
    # 容器节点存储了六个面的管道连接信息, 如果这个面还没有初始化
    # 则它不存在于 inputs/outputs 中。 如果已经初始化完成
    # 则它在 inputs/outputs 中将以 连接面:Opt[网络] 的方式表示。
    def __init__(self, inputs=None, outputs=None):
        # type: (dict[int, _NT | None] | None, dict[int, _NT | None] | None) -> None
        self.inited = False
        self.uninited_faces = {0, 1, 2, 3, 4, 5}
        self.inputs = {}  # type: dict[int, _NT | None]
        self.outputs = {}  # type: dict[int, _NT | None]
        if inputs is not None:
            self.inputs.update(inputs)
            for k in inputs:
                self.uninited_faces.discard(k)
        if outputs is not None:
            self.outputs.update(outputs)
            for k in outputs:
                self.uninited_faces.discard(k)
        self.update_init_status()

    def set_face(self, facing, io_mode, network):
        # type: (int, int, _NT | None) -> None
        self.uninited_faces.discard(facing)
        if io_mode & AP_MODE_INPUT:
            self.inputs[facing] = network
        if io_mode & AP_MODE_OUTPUT:
            self.outputs[facing] = network
        self.update_init_status()

    def update_init_status(self):
        self.inited = not self.uninited_faces

    def get_inputs(self):
        # type: () -> dict[int, _NT]
        return {k: v for k, v in self.inputs.items() if v is not None}

    def get_outputs(self):
        # type: () -> dict[int, _NT]
        return {k: v for k, v in self.outputs.items() if v is not None}

    def all_empty(self):
        return all(i is None for i in self.inputs.values()) and all(
            i is None for i in self.outputs.values()
        )

    def __repr__(self):
        return "ContainerNode({}, {})".format(self.inputs, self.outputs)
