# coding=utf-8
from skybluetech_scripts.tooldelta.define.item import Item

from ...common.define import flags
from ...common.define.id_enum import Machinery, Upgraders
from ...common.events.machinery.item_splitter import (
    ItemSplitterSettingsSetItem,
    ItemSplitterSettingsSetLabel,
    ItemSplitterSimpleAction,
)
from ...common.machinery_def.splitter_settings import (
    ITEM_SPLITTER_DEFAULT_ITEM,
    ITEM_SPLITTER_SETTINGS_LIMIT,
    K_RECORD_LABELS,
    K_SETTINGS_LIMIT,
    LoadSplitterSettings,
    SaveSplitterSettings,
)
from .. import transferlib
from ..transmitters.item_pipe.logic import (
    PushItemToNetworkAccessPoint,
    _get_chest_pair,
)
from ..transmitters.item_pipe.logic import (
    logic_module as item_pipe_logic,
)
from .basic import GUIControl, OperationListener, UpgradeControl
from .core import RegisterMachine

# 有空槽被监听者动态否决或存在外部 Radium 端口时的阶梯兜底步数（每步 5t：5t -> 10t -> 20t -> 40t）
_BLOCKED_RETRY_STEPS = (1, 2, 4, 8)


def _item_dedup_key(item):
    # type: (Item) -> tuple | None
    "仅对无耐久、无附魔、无 userData 的普通堆叠物品生成同 tick 失败去重键。"
    if item.durability or item.enchantData or item.modEnchantData or item.userData:
        return None
    return (item.newItemName, item.newAuxValue, item.customTips, item.extraId)


@RegisterMachine
class ItemSplitter(OperationListener, UpgradeControl, GUIControl):
    block_name = Machinery.ITEM_SPLITTER
    use_global_tick = True
    item_input_slots = (0, 1, 2)
    upgrade_slot_start = 3
    allow_upgraders = frozenset({
        Upgraders.GENERIC_SPLIT,
    })
    _cached_label_map = None
    _cached_output_networks = ()
    _routing_dirty = True
    _blocked_versions = None
    _blocked_needs_retry = False
    _blocked_retry_step = 0
    _blocked_retry_countdown = 0

    def __init__(self, dim, x, y, z, block_entity_data):
        super(ItemSplitter, self).__init__(dim, x, y, z, block_entity_data)
        self._cached_recorded_settings = None
        self._cached_label_map = None  # type: dict[str, int] | None
        self._cached_output_networks = ()
        self._cached_label_targets = {}
        self._routing_dirty = True
        self._sending_items = True
        self._blocked_versions = None
        self._blocked_needs_retry = False
        self._blocked_retry_step = 0
        self._blocked_retry_countdown = 0
        self.handler.SubscribeOnPeriodicTicking(self._item_splitter_on_ticking, 5, first_tick=1)
        self.handler.SubscribeOnSlotUpdate(self._item_splitter_on_slot_update)
        self.handler.SubscribeOnInvalidateCaches(self._item_splitter_on_invalidate_caches)

    def _wake_sending(self):
        # type: () -> None
        self._sending_items = True
        self._blocked_versions = None
        self._blocked_needs_retry = False
        self._blocked_retry_step = 0
        self._blocked_retry_countdown = 0

    def _rebuild_routing(self):
        # type: () -> None
        cnode = item_pipe_logic.GetContainerNode(
            self.dim, self.x, self.y, self.z, enable_cache=True
        )
        seen_nets = set()
        networks = []
        for net in cnode.get_outputs().values():
            if net not in seen_nets:
                seen_nets.add(net)
                networks.append(net)
        self._cached_output_networks = tuple(networks)

        label_targets = {}
        self_xyz = self.xyz
        seen_chest_pairs_by_label = {}
        for network in networks:
            for ap in network.get_input_access_points():
                target_pos = ap.target_pos
                if target_pos == self_xyz:
                    continue
                ap_label = ap.get_label()
                pair_pos = _get_chest_pair(network, target_pos)
                if pair_pos is not None:
                    pair_key = (
                        (target_pos, pair_pos)
                        if target_pos < pair_pos
                        else (pair_pos, target_pos)
                    )
                    seen_pairs = seen_chest_pairs_by_label.setdefault(ap_label, set())
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)
                label_targets.setdefault(ap_label, []).append((network, ap))
        self._cached_label_targets = {
            label: tuple(entries) for label, entries in label_targets.items()
        }
        self._routing_dirty = False

    def _item_splitter_on_ticking(self):
        if not self._sending_items:
            return
        if self._routing_dirty:
            self._rebuild_routing()
        blocked_versions = self._blocked_versions
        if blocked_versions is not None:
            pool = item_pipe_logic.networks_pool
            version_changed = False
            for net, ver in blocked_versions:
                if net not in pool:
                    self._routing_dirty = True
                    version_changed = True
                    break
                if net._cache_version != ver:
                    version_changed = True
                    break
            if not version_changed:
                if not self._blocked_needs_retry:
                    return
                if self._blocked_retry_countdown > 0:
                    self._blocked_retry_countdown -= 1
                    return
                if self._blocked_retry_step < len(_BLOCKED_RETRY_STEPS) - 1:
                    self._blocked_retry_step += 1
                self._blocked_retry_countdown = _BLOCKED_RETRY_STEPS[self._blocked_retry_step]
            else:
                if self._routing_dirty:
                    self._rebuild_routing()
                self._blocked_versions = None
                self._blocked_needs_retry = False
                self._blocked_retry_step = 0
                self._blocked_retry_countdown = 0

        has_item = False
        moved = False
        any_rejected = False
        failed_keys = None
        for slot in self.item_input_slots:
            item = self.GetSlotItem(slot)
            if item is None:
                continue
            has_item = True
            matched_label = self.get_label_by_item(item.id)
            dedup_key = _item_dedup_key(item)
            if (
                dedup_key is not None
                and failed_keys is not None
                and (matched_label, dedup_key) in failed_keys
            ):
                continue
            it, had_rejected = self._try_post_item_for_label(item, matched_label)
            if had_rejected:
                any_rejected = True
            if it is not None and it.id == item.id and it.count == item.count:
                if dedup_key is not None:
                    if failed_keys is None:
                        failed_keys = set()
                    failed_keys.add((matched_label, dedup_key))
                continue
            moved = True
            self.SetSlotItem(slot, it)
        # 状态灯: 空 = 缺少输入; 有物品但这一轮一件都没送出去 = 输出受阻
        self.UpdateDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT, not has_item)
        self.UpdateDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL, has_item and not moved)
        if not has_item:
            self._sending_items = False
            self._blocked_versions = None
            self._blocked_needs_retry = False
            self._blocked_retry_step = 0
            self._blocked_retry_countdown = 0
        elif not moved:
            self._blocked_versions = tuple(
                (net, net._cache_version) for net in self._cached_output_networks
            )
            # 仅在有空槽被动态否决或启用外部 Radium 传输时保留阶梯兜底重试；
            # 否则等待管网缓存版本/拓扑/自身槽位/规则变化精准唤醒
            needs_retry = any_rejected or transferlib.supports_items()
            self._blocked_needs_retry = needs_retry
            if needs_retry and self._blocked_retry_countdown <= 0:
                self._blocked_retry_countdown = _BLOCKED_RETRY_STEPS[self._blocked_retry_step]
        else:
            self._blocked_versions = None
            self._blocked_needs_retry = False
            self._blocked_retry_step = 0
            self._blocked_retry_countdown = 0

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        return UpgradeControl.IsValidInput(self, slot, item)

    def _item_splitter_on_slot_update(self, slot):
        # 无论输入槽还是升级槽变动，都立即唤醒分拣器
        self._wake_sending()

    def _item_splitter_on_invalidate_caches(self):
        self._routing_dirty = True
        self._wake_sending()

    def _try_post_item_for_label(self, item, matched_label):
        # type: (Item, int) -> tuple[Item | None, bool]
        targets = self._cached_label_targets.get(matched_label)
        if not targets:
            return item, False
        pool = item_pipe_logic.networks_pool
        had_rejected = False
        for network, ap in targets:
            if network not in pool:
                self._routing_dirty = True
                continue
            ret_item, rejected = PushItemToNetworkAccessPoint(network, ap, item)
            if rejected:
                had_rejected = True
            if ret_item is None:
                return None, had_rejected
            item = ret_item
        return item, had_rejected

    def try_post_item_by_label(self, item):
        # type: (Item) -> Item | None
        if self._routing_dirty:
            self._rebuild_routing()
        matched_label = self.get_label_by_item(item.id)
        rest, _ = self._try_post_item_for_label(item, matched_label)
        return rest

    def _get_label_map(self):
        # type: () -> dict[str, int]
        label_map = self._cached_label_map
        if label_map is None:
            label_map = {}
            for label, item_id in self.record_settings:
                if item_id not in label_map:
                    label_map[item_id] = label
            self._cached_label_map = label_map
        return label_map

    def get_label_by_item(self, item_id):
        # type: (str) -> int
        label = self._get_label_map().get(item_id)
        if label is not None:
            return label
        return 0 if self.HasUpgrader(Upgraders.GENERIC_SPLIT) else -1

    def on_add_setting(self):
        if len(self.record_settings) >= self.settings_limit:
            return
        self.record_settings.append((0, ITEM_SPLITTER_DEFAULT_ITEM))
        self.save_settings()

    def on_delete_setting(self, index):
        # type: (int) -> None
        if not 0 <= index < len(self.record_settings):
            return
        self.record_settings.pop(index)
        self.save_settings()

    def on_set_item(self, index, item):
        # type: (int, str) -> None
        if not 0 <= index < len(self.record_settings):
            return
        self.record_settings[index] = (self.record_settings[index][0], item)
        self.save_settings()

    def on_set_label(self, index, label):
        # type: (int, int) -> None
        if not 0 <= index < len(self.record_settings):
            return
        self.record_settings[index] = (label, self.record_settings[index][1])
        self.save_settings()

    @property
    def settings_limit(self):
        # type: () -> int
        return self.bdata[K_SETTINGS_LIMIT] or ITEM_SPLITTER_SETTINGS_LIMIT

    @settings_limit.setter
    def settings_limit(self, value):
        # type: (int) -> None
        self.bdata[K_SETTINGS_LIMIT] = value

    @property
    def record_settings(self):
        if self._cached_recorded_settings is None:
            self._cached_recorded_settings = LoadSplitterSettings(
                self.bdata[K_RECORD_LABELS], ITEM_SPLITTER_DEFAULT_ITEM
            )
        return self._cached_recorded_settings

    @record_settings.setter
    def record_settings(self, value):
        # type: (list[tuple[int, str]]) -> None
        self._cached_recorded_settings = value
        self.save_settings()

    def save_settings(self):
        self._cached_label_map = None
        self._wake_sending()
        self.bdata[K_RECORD_LABELS] = SaveSplitterSettings(self.record_settings)


@ItemSplitter.ForOperation(ItemSplitterSimpleAction)
def onSimpleAction(event, machine):
    # type: (ItemSplitterSimpleAction, ItemSplitter) -> None
    if event.action == event.ACTION_ADD_SETTING:
        machine.on_add_setting()
    elif event.action == event.ACTION_REMOVE_SETTING and isinstance(event.extra, int):
        machine.on_delete_setting(event.extra)


@ItemSplitter.ForOperation(ItemSplitterSettingsSetLabel)
def onSetLabel(event, machine):
    # type: (ItemSplitterSettingsSetLabel, ItemSplitter) -> None
    if not isinstance(event.label, int) or not isinstance(event.setting_index, int):
        return
    machine.on_set_label(event.setting_index, event.label)


@ItemSplitter.ForOperation(ItemSplitterSettingsSetItem)
def onSetItem(event, machine):
    # type: (ItemSplitterSettingsSetItem, ItemSplitter) -> None
    if (
        not isinstance(event.setting_index, int)
        or not isinstance(event.item_id, str)
        or len(event.item_id) > 256
    ):
        return
    machine.on_set_item(event.setting_index, event.item_id)
