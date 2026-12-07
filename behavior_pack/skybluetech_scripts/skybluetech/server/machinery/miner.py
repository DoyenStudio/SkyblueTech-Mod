# coding=utf-8
from math import ceil

from mod.server.extraServerApi import GetMinecraftEnum
from skybluetech_scripts.tooldelta.define import Item
from skybluetech_scripts.tooldelta.define.block import BlockBasicInfo
from skybluetech_scripts.tooldelta.events.server import (
    ServerBlockUseEvent,
    ServerEntityTryPlaceBlockEvent,
    ServerPlayerTryDestroyBlockEvent,
)
from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.utils.timer import ExecLater

from ...common.define import flags
from ...common.define.id_enum import Machinery, Upgraders
from ...common.define.machinery import EnergyIOMode
from ...common.machinery_def.miner import (
    K_DIGGING_POS,
    K_WORK_MODE,
    LAYER_BASE_OFFSETS,
    LAYER_TO_BASE_OFFSET,
    LAYER_TO_CONTROLLER_OFFSET,
    MAX_FLUID_VOLUME,
    MINING_DEPTH_Y,
    MINING_RADIUS_EXPANDED,
    MINING_RADIUS_NORMAL,
    MinerLayer,
    RUNNING_POWER,
    STORE_RF_MAX,
    USE_FLUID,
    VOLUME_COST_ONCE,
    WorkMode,
)
from .basic import BatchWorkControl, GUIControl, MultiFluidContainer
from .core import RegisterMachine
from .core.pool import GetLoadedMachine

ItemPosType = GetMinecraftEnum().ItemPosType
GameType = GetMinecraftEnum().GameType

AIR_BLOCK = {"name": "minecraft:air", "aux": 0}
K_MINING_FINISHED = "mining_finished"
K_LAST_SCANNED_Y = "last_scanned_y"
MAX_EMPTY_LAYERS_PER_SCAN = 4

_can_mine_cache = {}  # type: dict[str, bool]
_destroying_miners = set()
_dropped_miners_this_tick = set()
_creative_destroyed_pos = set()


@ServerPlayerTryDestroyBlockEvent.Listen()
def _on_try_destroy_miner(event):
    # type: (ServerPlayerTryDestroyBlockEvent) -> None
    if event.fullName != Machinery.MINER:
        return
    if CF.CreateGame(LEVEL_ID).GetPlayerGameType(event.playerId) == GameType.Creative:
        pos_key = (event.dimensionId, event.x, event.y, event.z)
        _creative_destroyed_pos.add(pos_key)
        ExecLater(0, _creative_destroyed_pos.discard, pos_key)


def _can_mine_ore(block_id):
    # type: (str) -> bool
    cached = _can_mine_cache.get(block_id)
    if cached is not None:
        return cached
    if not block_id.endswith("_ore"):
        _can_mine_cache[block_id] = False
        return False
    raw_info = CF.CreateBlockInfo(LEVEL_ID).GetBlockBasicInfo(block_id)
    if not raw_info:
        _can_mine_cache[block_id] = False
        return False
    destroy_time = BlockBasicInfo.unmarshal(raw_info).destroyTime
    result = destroy_time > 0 and destroy_time < 40
    _can_mine_cache[block_id] = result
    return result


@RegisterMachine
class Miner(BatchWorkControl, GUIControl, MultiFluidContainer):
    block_name = Machinery.MINER
    use_global_tick = True
    store_rf_max = STORE_RF_MAX
    running_power = RUNNING_POWER
    origin_process_ticks = 20 * 8  # 8s
    # 线缆与润滑油管道仅允许从控制器四个侧面 (north/south/west/east) 接入
    energy_io_mode = (
        EnergyIOMode.NONE,
        EnergyIOMode.NONE,
        EnergyIOMode.INPUT,
        EnergyIOMode.INPUT,
        EnergyIOMode.INPUT,
        EnergyIOMode.INPUT,
    )
    fluid_slot_max_volumes = {0: MAX_FLUID_VOLUME}
    fluid_input_slots = (0,)
    fluid_output_slots = ()
    fluid_io_mode = (2, 2, 0, 0, 0, 0)
    item_output_slots = (0, 1, 2, 3, 4, 5, 6, 7)
    auto_eject_allowed_faces = (1,)
    upgrade_slot_start = 8
    upgrade_slots = 4
    allow_upgraders = frozenset({
        Upgraders.GENERIC_AUTO_EJECTION,
        Upgraders.BASIC_SPEED_UPGRADER,
        Upgraders.BASIC_ENERGY_UPGRADER,
        Upgraders.GENERIC_EXPANSION_UPGRADER,
    })

    def __init__(self, dim, x, y, z, block_entity_data):
        states = CF.CreateBlockState(LEVEL_ID).GetBlockStates((x, y, z), dim)
        if states is None:
            raise ValueError("Miner BlockState None")
        self.layer = states.get("skybluetech:layer", MinerLayer.BASE)  # type: int
        self.is_base_block = self.layer == MinerLayer.BASE
        self.is_controller = self.layer == MinerLayer.CONTROLLER
        self._mining_radius = MINING_RADIUS_NORMAL
        self._area_ready = False

        if not self.is_controller:
            self.use_global_tick = False
            self.is_non_energy_machine = True
            self.energy_io_mode = (EnergyIOMode.NONE,) * 6
            self.fluid_io_mode = (2, 2, 2, 2, 2, 2)
            self.fluid_slot_max_volumes = {}
            self.fluid_input_slots = ()
            self.fluid_output_slots = ()
            self.item_input_slots = ()
            self.item_output_slots = ()
            self.auto_eject_allowed_faces = ()
            self.upgrade_slots = 0

        super(Miner, self).__init__(dim, x, y, z, block_entity_data)

        if not self.is_controller:
            self.handler.UnsubscribeOnClick(self._gui_control_on_click)
            self.handler.SubscribeOnClick(self._miner_proxy_on_click)
            if self.is_base_block:
                self.handler.SubscribeOnPlaced(self._miner_on_placed)
            self.handler.SubscribeOnDestroy(self._miner_on_destroy)
            return

        self._cached_mining_finished = None  # type: bool | None
        self._cached_last_scanned_y = None  # type: int | None
        self._cached_work_mode = None  # type: int | None
        self._layer_ores = []  # type: list[tuple[int, int, int]]
        self._current_target = None  # type: tuple[int, int, int] | None
        self._is_scanning = False

        self._init_mining_area()
        self._area_ready = True

        saved_pos = self.bdata[K_DIGGING_POS]
        if not saved_pos:
            self._write_digging_pos((0, 0, 0))

        if self.mining_min_y > self.mining_max_y:
            self.mining_finished = True
            self._next_scan_y = self.mining_max_y + 1
        elif not self.mining_finished:
            saved_y = self.last_scanned_y
            if saved_y is None or saved_y < self.mining_min_y:
                self._next_scan_y = self.mining_min_y
            else:
                self._next_scan_y = saved_y
        else:
            self._next_scan_y = self.mining_max_y + 1

        self.init_flags()
        self.handler.SubscribeOnSlotUpdate(self._miner_on_slot_update)
        self.handler.SubscribeOnFluidSlotUpdate(self._miner_on_fluid_slot_update)
        self.handler.SubscribeOnClick(self._miner_controller_on_click)
        self.handler.SubscribeOnSlowTicking(self._miner_on_slow_ticking)
        self.handler.SubscribeOnDeactiveFlagsChanged(self._miner_on_deactive_flags_changed)
        self.handler.SubscribeOnDestroy(self._miner_on_destroy)
        self.update_work_mode()

    @classmethod
    def OnPrePlaced(cls, event):
        # type: (ServerEntityTryPlaceBlockEvent) -> None
        block_comp = CF.CreateBlockInfo(LEVEL_ID)
        block_id = event.fullName
        dim = event.dimensionId
        x, y, z = event.x, event.y, event.z
        facing = event.face
        for layer, (dx, dy, dz) in LAYER_BASE_OFFSETS.items():
            if layer == MinerLayer.BASE:
                continue
            if not block_comp.MayPlace(block_id, (x + dx, y + dy, z + dz), facing, dim):
                event.cancel()
                return

    def _miner_on_placed(self, _):
        if not self.is_base_block:
            return
        block_comp = CF.CreateBlockInfo(LEVEL_ID)
        state_comp = CF.CreateBlockState(LEVEL_ID)
        placed = []
        for layer, (dx, dy, dz) in LAYER_BASE_OFFSETS.items():
            if layer == MinerLayer.BASE:
                continue
            pos = (self.x + dx, self.y + dy, self.z + dz)
            aux = state_comp.GetBlockAuxValueFromStates(
                self.block_name,
                {"skybluetech:layer": layer},
            )
            if block_comp.SetBlockNew(
                pos,
                {"name": self.block_name, "aux": aux},
                0,
                dimensionId=self.dim,
            ):
                placed.append(pos)
            else:
                key = (self.dim, (self.x, self.y, self.z))
                _destroying_miners.add(key)
                try:
                    for p in placed:
                        block_comp.SetBlockNew(p, AIR_BLOCK, 0, dimensionId=self.dim)
                finally:
                    _destroying_miners.discard(key)
                return

    def _miner_on_destroy(self):
        base_pos = self.get_base_pos()
        key = (self.dim, base_pos)
        is_creative = (self.dim, self.x, self.y, self.z) in _creative_destroyed_pos
        _creative_destroyed_pos.discard((self.dim, self.x, self.y, self.z))
        if key in _destroying_miners:
            return
        _destroying_miners.add(key)
        try:
            block_comp = CF.CreateBlockInfo(LEVEL_ID)
            state_comp = CF.CreateBlockState(LEVEL_ID)
            bx, by, bz = base_pos
            for layer, (dx, dy, dz) in LAYER_BASE_OFFSETS.items():
                if layer == self.layer:
                    continue
                pos = (bx + dx, by + dy, bz + dz)
                if (block_comp.GetBlockNew(pos, self.dim) or {}).get("name") != self.block_name:
                    continue
                states = state_comp.GetBlockStates(pos, self.dim)
                if states is not None and states.get("skybluetech:layer") == layer:
                    # 破坏非控制器部件时用 mode=1 移除控制器，使容器内物品与升级卡完整掉落
                    mode = 1 if layer == MinerLayer.CONTROLLER else 0
                    block_comp.SetBlockNew(pos, AIR_BLOCK, mode, dimensionId=self.dim)
            # 按 (dim, base_pos) 同 tick 去重，防止连锁挖掘同时破坏 6 格导致多次掉落
            if key not in _dropped_miners_this_tick:
                _dropped_miners_this_tick.add(key)
                ExecLater(0, _dropped_miners_this_tick.discard, key)
                if not is_creative:
                    GetServer().CreateEngineItemEntity(
                        Item(self.block_name, count=1).marshal(),
                        self.dim,
                        (bx + 0.5, by + 0.5, bz + 0.5),
                    )
        finally:
            _destroying_miners.discard(key)

    def _miner_proxy_on_click(self, event, extra_datas=None):
        # type: (ServerBlockUseEvent, dict | None) -> None
        event.cancel()
        ctrl_pos = self.get_controller_pos()
        ctrl_block = CF.CreateBlockInfo(LEVEL_ID).GetBlockNew(ctrl_pos, self.dim) or {}
        ctrl_states = CF.CreateBlockState(LEVEL_ID).GetBlockStates(ctrl_pos, self.dim) or {}
        if (
            ctrl_block.get("name") != self.block_name
            or ctrl_states.get("skybluetech:layer") != MinerLayer.CONTROLLER
        ):
            return
        CF.CreateBlockInfo(event.playerId).PlayerUseItemToPos(
            ctrl_pos, ItemPosType.CARRIED, 0, event.face
        )

    def _miner_controller_on_click(self, event, extra_datas=None):
        self.update_work_mode()

    def on_player_interact_with_bucket(self, player_id, test=False):
        # type: (str, bool) -> bool
        if not self.is_controller:
            ctrl = self.get_controller()
            if ctrl is None:
                return False
            return ctrl.on_player_interact_with_bucket(player_id, test=test)
        return super(Miner, self).on_player_interact_with_bucket(player_id, test=test)

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        if not self.is_controller:
            return False
        return super(Miner, self).IsValidInput(slot, item)

    def IsValidFluidInput(self, slot, fluid_id):
        # type: (int, str) -> bool
        return self.is_controller and slot == 0 and fluid_id == USE_FLUID

    def AddPower(self, rf):
        # type: (int) -> tuple[bool, int]
        if not self.is_controller:
            return False, rf
        return super(Miner, self).AddPower(rf)

    def UpdateUpgraders(self, upgraders):
        # type: (dict[str, int]) -> None
        super(Miner, self).UpdateUpgraders(upgraders)
        if not self.is_controller:
            return
        new_radius = (
            MINING_RADIUS_EXPANDED
            if self.HasUpgrader(Upgraders.GENERIC_EXPANSION_UPGRADER)
            else MINING_RADIUS_NORMAL
        )
        if self._area_ready and new_radius != self._mining_radius:
            self._on_mining_radius_changed(new_radius)
        else:
            self._mining_radius = new_radius

    def _miner_on_slot_update(self, slot):
        if (
            slot in self.item_output_slots
            and self.HasDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)
            and self._has_empty_output_slot()
        ):
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)

    def _miner_on_fluid_slot_update(self, slot, is_final):
        fluid = self.fluids[0]
        if fluid.fluid_id != USE_FLUID or fluid.volume < VOLUME_COST_ONCE:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)
        else:
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)

    def _miner_on_deactive_flags_changed(self, flush=True):
        self.update_work_mode()

    def _miner_on_slow_ticking(self, elapsed_ticks=1):
        if self.mining_finished or not self.IsActive() or not self.PowerEnough():
            return
        if self._current_target is None and not self._ensure_target():
            if not self.mining_finished and self.IsActive():
                self.handler.LimitSlowTickDelay(1)
            return
        while elapsed_ticks > 0 and self.IsActive() and not self.mining_finished:
            if self._current_target is None:
                if not self._ensure_target():
                    if not self.mining_finished and self.IsActive():
                        self.handler.LimitSlowTickDelay(1)
                    return
            if self.ticks_left <= 0:
                if not self.ProcessOnce():
                    return
                self.run_once()
                elapsed_ticks -= 1
                continue
            steps = elapsed_ticks
            if self.reduce_ticks > 0:
                steps = min(steps, int(ceil(self.ticks_left / float(self.reduce_ticks))))
            paid = self.PayWorkTicks(steps)
            if not paid:
                return
            self.ticks_left -= paid * self.reduce_ticks
            elapsed_ticks -= paid
        if self.IsActive() and not self.mining_finished and self.reduce_ticks > 0:
            remaining = max(0, int(ceil(self.ticks_left / float(self.reduce_ticks))))
            self.handler.LimitSlowTickDelay(remaining + 1)

    def init_flags(self):
        fluid = self.fluids[0]
        if fluid.fluid_id != USE_FLUID or fluid.volume < VOLUME_COST_ONCE:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)
        if not self._has_empty_output_slot():
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)

    def _has_empty_output_slot(self):
        return any(
            self.GetSlotItem(slot, get_user_data=False) is None
            for slot in self.item_output_slots
        )

    def _init_mining_area(self):
        bx, by, bz = self.get_base_pos()
        radius = self._mining_radius
        self.mining_min_x = bx - radius
        self.mining_max_x = bx + radius
        self.mining_min_z = bz - radius
        self.mining_max_z = bz + radius
        self.mining_min_y = max(-63, by - MINING_DEPTH_Y)
        self.mining_max_y = by - 1
        min_cx = self.mining_min_x >> 4
        max_cx = self.mining_max_x >> 4
        min_cz = self.mining_min_z >> 4
        max_cz = self.mining_max_z >> 4
        self._chunk_check_positions = tuple(
            (cx << 4, by, cz << 4)
            for cx in range(min_cx, max_cx + 1)
            for cz in range(min_cz, max_cz + 1)
        )

    def _on_mining_radius_changed(self, new_radius):
        # type: (int) -> None
        self.handler.FlushSlowTicks()
        old_radius = self._mining_radius
        self._mining_radius = new_radius
        self._init_mining_area()
        if new_radius > old_radius:
            self._layer_ores = []
            self._current_target = None
            if self.mining_min_y <= self.mining_max_y:
                self.mining_finished = False
                self._next_scan_y = self.mining_min_y
                self.last_scanned_y = self.mining_min_y
        else:
            self._layer_ores = [
                pos for pos in self._layer_ores if self._pos_in_mining_area(pos)
            ]
            if (
                self._current_target is not None
                and not self._pos_in_mining_area(self._current_target)
            ):
                self._current_target = None
        self.update_work_mode()

    def _pos_in_mining_area(self, pos):
        # type: (tuple[int, int, int]) -> bool
        x, y, z = pos
        return (
            self.mining_min_x <= x <= self.mining_max_x
            and self.mining_min_y <= y <= self.mining_max_y
            and self.mining_min_z <= z <= self.mining_max_z
        )

    def _chunks_loaded(self):
        # type: () -> bool
        chunk_comp = CF.CreateChunkSource(LEVEL_ID)
        return all(
            chunk_comp.CheckChunkState(self.dim, pos)
            for pos in self._chunk_check_positions
        )

    def _ensure_target(self):
        # type: () -> bool
        if self._current_target is not None:
            return True
        if self._pop_next_ore():
            return True
        if not self._chunks_loaded():
            if not self._is_scanning:
                self._is_scanning = True
                self.update_work_mode()
            return False
        block_comp = CF.CreateBlock(LEVEL_ID)
        scanned_empty = 0
        while self._next_scan_y <= self.mining_max_y:
            layer_y = self._next_scan_y
            palette = block_comp.GetBlockPaletteBetweenPos(
                self.dim,
                (self.mining_min_x, layer_y, self.mining_min_z),
                (self.mining_max_x, layer_y, self.mining_max_z),
                eliminateAir=False,
            )
            if palette is None:
                if not self._is_scanning:
                    self._is_scanning = True
                    self.update_work_mode()
                return False
            serialized = palette.SerializeBlockPalette()
            common = serialized.get("common") if serialized else None
            ore_names = {
                block_id
                for block_id, _aux in (common.keys() if common else ())
                if _can_mine_ore(block_id)
            }
            self._next_scan_y = layer_y + 1
            if not ore_names:
                scanned_empty += 1
                if scanned_empty >= MAX_EMPTY_LAYERS_PER_SCAN:
                    self.last_scanned_y = self._next_scan_y
                    if not self._is_scanning:
                        self._is_scanning = True
                        self.update_work_mode()
                    return False
                continue
            ores = []
            min_x = self.mining_min_x
            min_z = self.mining_min_z
            for ore_name in ore_names:
                for lx, ly, lz in palette.GetLocalPosListOfBlocks(ore_name) or ():
                    ores.append((min_x + lx, layer_y + ly, min_z + lz))
            if not ores:
                continue
            ores.sort(reverse=True)
            self._layer_ores = ores
            self.last_scanned_y = layer_y
            return self._pop_next_ore()

        self.mining_finished = True
        self._is_scanning = False
        self.update_work_mode()
        return False

    def _pop_next_ore(self):
        # type: () -> bool
        if not self._layer_ores:
            return False
        pos = self._layer_ores.pop()
        self._current_target = pos
        self._write_digging_pos(pos)
        self.last_scanned_y = pos[1]
        if self._is_scanning:
            self._is_scanning = False
            self.update_work_mode()
        return True

    def run_once(self):
        target = self._current_target
        self._current_target = None
        if target is None:
            return False
        mx, my, mz = target
        block_id = (
            CF.CreateBlockInfo(LEVEL_ID).GetBlockNew((mx, my, mz), self.dim) or {}
        ).get("name")
        if block_id is None or not _can_mine_ore(block_id):
            return False
        self.fluids[0].volume -= VOLUME_COST_ONCE
        self._on_reduced_fluid(0, USE_FLUID, VOLUME_COST_ONCE, True)
        items = self.mine_and_collect(mx, my, mz)
        for item in items:
            rest = self.OutputItem(item)
            if rest is not None:
                GetServer().CreateEngineItemEntity(
                    rest.marshal(),
                    self.dim,
                    (self.x, self.y + 1, self.z),
                )
                self.SetDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)
        if not self.mining_finished and self._layer_ores:
            self._pop_next_ore()
        return True

    def mine_and_collect(self, mx, my, mz):
        # type: (int, int, int) -> list[Item]
        res = CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
            (mx, my, mz),
            AIR_BLOCK,
            1,
            dimensionId=self.dim,
        )
        if res is None:
            return []
        entity_ids = CF.CreateGame(LEVEL_ID).GetEntitiesInSquareArea(
            None,
            (mx, my, mz),
            (mx + 1, my + 1, mz + 1),
            self.dim,
        ) or []
        items = []  # type: list[Item]
        for entity_id in entity_ids:
            raw_item = CF.CreateItem(LEVEL_ID).GetDroppedItem(entity_id, True)
            dropped = Item.from_dict(raw_item) if raw_item is not None else None
            if dropped is None:
                continue
            items.append(dropped)
            GetServer().DestroyEntity(entity_id)
        return items

    def update_work_mode(self):
        if not self.is_controller:
            return
        myflags = self.deactive_flags
        if self.mining_finished:
            work_mode = WorkMode.FINISHED
        elif myflags & flags.DEACTIVE_FLAG_OUTPUT_FULL:
            work_mode = WorkMode.OUTPUT_FULL
        elif myflags & flags.DEACTIVE_FLAG_NO_INPUT:
            work_mode = WorkMode.FLUID_LACK
        elif myflags & flags.DEACTIVE_FLAG_POWER_LACK:
            work_mode = WorkMode.POWER_LACK
        elif myflags != 0:
            work_mode = WorkMode.OTHER
        elif self._is_scanning:
            work_mode = WorkMode.FAST_SKIP
        else:
            work_mode = WorkMode.WORKING
        if self._cached_work_mode != work_mode:
            self._cached_work_mode = work_mode
            self.bdata[K_WORK_MODE] = work_mode

    def get_base_pos(self):
        # type: () -> tuple[int, int, int]
        dx, dy, dz = LAYER_TO_BASE_OFFSET.get(self.layer, (0, 0, 0))
        return (self.x + dx, self.y + dy, self.z + dz)

    def get_controller_pos(self):
        # type: () -> tuple[int, int, int]
        dx, dy, dz = LAYER_TO_CONTROLLER_OFFSET.get(self.layer, (0, 0, 0))
        return (self.x + dx, self.y + dy, self.z + dz)

    def get_controller(self):
        # type: () -> Miner | None
        if self.is_controller:
            return self
        ctrl = GetLoadedMachine(self.dim, *self.get_controller_pos())
        if isinstance(ctrl, Miner) and ctrl.is_controller:
            return ctrl
        return None

    def _write_digging_pos(self, pos):
        # type: (tuple[int, int, int]) -> None
        self.bdata[K_DIGGING_POS] = list(pos)

    @property
    def mining_finished(self):
        # type: () -> bool
        if self._cached_mining_finished is None:
            self._cached_mining_finished = bool(self.bdata[K_MINING_FINISHED] or False)
        return self._cached_mining_finished

    @mining_finished.setter
    def mining_finished(self, value):
        # type: (bool) -> None
        val = bool(value)
        if self._cached_mining_finished != val:
            self._cached_mining_finished = val
            self.bdata[K_MINING_FINISHED] = val

    @property
    def last_scanned_y(self):
        # type: () -> int | None
        if self._cached_last_scanned_y is None:
            self._cached_last_scanned_y = self.bdata[K_LAST_SCANNED_Y]
        return self._cached_last_scanned_y

    @last_scanned_y.setter
    def last_scanned_y(self, value):
        # type: (int) -> None
        if self._cached_last_scanned_y != value:
            self._cached_last_scanned_y = value
            self.bdata[K_LAST_SCANNED_Y] = value
