# coding=utf-8
from skybluetech_scripts.skybluetech.common.define.id_enum.blocks import ItemPipe
from skybluetech_scripts.skybluetech.common.misc.transmitter import TransmitterType
from ..base import BaseNetwork, BaseAccessPoint

TRANSFER_SPEED_MAPPING = {
    ItemPipe.STEEL: 1,
    ItemPipe.INVAR: 2,
}  # pre 0.2s


class ItemPipeNetwork(BaseNetwork["ItemPipeAccessPoint"]):
    network_type = TransmitterType.ITEM_PIPE
    _cache_version = 0

    def __init__(self, dim, group_inputs, group_outputs, nodes, transmitter_id):
        # type: (int, set[ItemPipeAccessPoint], set[ItemPipeAccessPoint], set[tuple[int, int, int]], str) -> None
        super(ItemPipeNetwork, self).__init__(
            dim, group_inputs, group_outputs, nodes, transmitter_id
        )
        # 跨 tick 容器缓存, 由 onNetworkTick 与 PushItemToGenericContainer 共享, 容器内容变化时经事件失效
        self._cache_block_names = {}  # type: dict[tuple[int, int, int], str]
        self._cache_slotposes = {}  # type: dict[tuple[int, int, int], tuple[tuple[int, ...], tuple[int, ...]]]
        self._cache_slotitems = {}  # type: dict[tuple[int, int, int], dict[int, Item | None]]
        self._cache_slot_summary = {}  # type: dict[tuple[int, int, int], object]
        self._cache_chest_pairs = {}  # type: dict[tuple[int, int, int], tuple[int, int, int] | None]
        self._cache_version = 0
        # Radium 端口句柄缓存与空闲轮询退避状态（事件变化时立刻归零唤醒）
        self._cache_endpoints = {}
        self._idle_steps = 0
        self._poll_countdown = 0
        # 输出端轮询游标, 用于公平分配容量
        self._output_cursor = 0

    def wake_transfer(self):
        # type: () -> None
        self._idle_steps = 0
        self._poll_countdown = 0
        self._cache_version += 1

    def invalidate_sorted_access_points(self):
        # type: () -> None
        super(ItemPipeNetwork, self).invalidate_sorted_access_points()
        self._cache_endpoints.clear()
        self.wake_transfer()

    @classmethod
    def calc_transfer_speed(cls, block_name):
        # type: (str) -> int
        return TRANSFER_SPEED_MAPPING.get(block_name, 1) * 5

    def __repr__(self):
        return "ItemPipeNetwork({}, {}, {})".format(
            self.dim, self.group_inputs, self.group_outputs
        )


class ItemPipeAccessPoint(BaseAccessPoint["ItemPipeNetwork"]):
    def __repr__(self):
        return "ItemPipeAP({}, {}, {}, {}, {})".format(
            self.dim, self.x, self.y, self.z, self.access_facing
        )
