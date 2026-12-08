# coding=utf-8
from skybluetech_scripts.tooldelta.define import Item
from skybluetech_scripts.tooldelta.define.block import BlockBasicInfo
from skybluetech_scripts.tooldelta.events.server import BlockNeighborChangedServerEvent
from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

from ...common.define import flags
from ...common.define.id_enum import Machinery, Upgraders
from ...common.machinery_def.mini_miner import (
    BLOCK_CAN_MINE,
    K_DIGGING_POS,
    K_WORK_MODE,
    MAX_FLUID_VOLUME,
    RUNNING_POWER,
    USE_FLUID,
    VOLUME_COST_ONCE,
    WorkMode,
)
from .basic import (
    BaseSpeedControl,
    GUIControl,
    MultiFluidContainer,
    UpgradeControl,
)
from .core import RegisterMachine
from .utils.transmitter_conn import TransmitterConn

block_basic_info_cache = {}  # type: dict[str, BlockBasicInfo]

# TODO: 会使领地模组失效
K_MINING_FINISHED = "mining_finished"
K_LAST_SCANNED_Y = "last_scanned_y"

TCON = TransmitterConn(item_pipe=True, fluid_pipe=True)


@RegisterMachine
class MiniMiner(UpgradeControl, GUIControl, MultiFluidContainer):
    block_name = Machinery.MINI_MINER
    use_global_tick = True
    fluid_slot_max_volumes = {0: MAX_FLUID_VOLUME}
    fluid_input_slots = (0,)
    fluid_output_slots = ()
    migrate_legacy_fluid_data = True
    fluid_io_fix_mode = 0
    fluid_io_mode = (0, 0, 0, 0, 0, 0)
    item_output_slots = (0, 1, 2, 3, 4, 5, 6, 7)
    running_power = RUNNING_POWER
    upgrade_slot_start = 8
    allow_upgraders = frozenset({Upgraders.GENERIC_AUTO_EJECTION})
    origin_process_ticks = 20

    def __init__(self, dim, x, y, z, block_entity_data):
        super(MiniMiner, self).__init__(dim, x, y, z, block_entity_data)
        self.size_x = 15
        self.size_y = 64
        self.size_z = 15
        self.set_digging_pos((0, 0, 0))
        self._cached_mining_finished = None
        self._sum_fast_skip_times = 0
        self._fast_skiped = False
        self._need_go_next = False
        self.init_mining_area()
        if not self.mining_finished:
            self.init_mine_pos_iterator()
        else:
            self.mine_pos_iterator = None
            self.bdata[K_WORK_MODE] = WorkMode.FINISHED
        self.init_flags()
        self.handler.SubscribeOnPlaced(self._mini_miner_on_placed)
        self.handler.SubscribeOnNeighborChanged(self._mini_miner_on_neighbor_changed)
        self.handler.SubscribeOnSlotUpdate(self._mini_miner_on_slot_update)
        self.handler.SubscribeOnFluidSlotUpdate(self._mini_miner_on_fluid_slot_update)
        self.handler.SubscribeOnClick(self._mini_miner_on_click)
        self.handler.SubscribeOnTicking(self._mini_miner_on_ticking)
        self.handler.SubscribeOnDeactiveFlagsChanged(self._mini_miner_on_deactive_flags_changed)
        self.update_work_mode()

    def _mini_miner_on_placed(self, _):
        TCON.block_placed(self)

    def _mini_miner_on_neighbor_changed(self, event):
        # type: (BlockNeighborChangedServerEvent) -> None
        TCON.neighbor_block_changed(self, event)

    def _mini_miner_on_slot_update(self, slot):
        if (
            slot in self.item_output_slots
            and self.HasDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)
            and self._has_empty_output_slot()
        ):
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)

    def _mini_miner_on_fluid_slot_update(self, slot, is_final):
        if self.fluids[0].fluid_id != USE_FLUID or self.fluids[0].volume < VOLUME_COST_ONCE:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)
        else:
            self.UnsetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)

    def _mini_miner_on_click(self, event, extra_datas=None):
        self.update_work_mode()

    def _mini_miner_on_ticking(self):
        # 获取下一个需要挖掘的方块位置
        # 无法获取: return
        # 如果本位置需要 fast skip: fast skip 并 return
        if self.IsActive() and not self.mining_finished and self.PowerEnough():
            if self._need_go_next:
                can_continue = self.go_next()
                self._need_go_next = False
                if not can_continue:
                    return
            if self._sum_fast_skip_times > 20:
                if self.last_scanned_y is None:
                    self._sum_fast_skip_times = 0
                    return
                if self.layer_can_skip(self.last_scanned_y):
                    self.last_scanned_y += 1
                    self.init_mine_pos_iterator()
                    self.go_next()
                    self._need_go_next = False
                    return
                else:
                    self._sum_fast_skip_times = 0
            elif not self.fast_skip():
                self._sum_fast_skip_times += 1
                self._need_go_next = True
                return
            self.ReducePower()
            if BaseSpeedControl.ProcessOnce(self):
                self.run_once()
                self._need_go_next = True


    def _mini_miner_on_deactive_flags_changed(self, flush=True):
        self.update_work_mode()

    def init_flags(self):
        if self.fluids[0].fluid_id != USE_FLUID or self.fluids[0].volume < VOLUME_COST_ONCE:
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_NO_INPUT)
        if not self._has_empty_output_slot():
            self.SetDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)

    def _has_empty_output_slot(self):
        return any(
            self.GetSlotItem(slot, get_user_data=False) is None
            for slot in self.item_output_slots
        )

    def init_mining_area(self):
        x_offset = -self.size_x // 2
        y_offset = -self.size_y
        z_offset = -self.size_z // 2
        self.mining_area_volume = self.size_x * self.size_y * self.size_z
        self.mining_min_x = self.x + x_offset
        self.mining_max_x = self.x + x_offset + self.size_x
        self.mining_min_y = max(-63, self.y + y_offset)
        self.mining_max_y = self.y + y_offset + self.size_y
        self.mining_min_z = self.z + z_offset
        self.mining_max_z = self.z + z_offset + self.size_z

    def fast_skip(self):
        if self._fast_skiped:
            # print "fast skip 1"
            return True
        x, y, z = self._next_pos
        block_id = (CF.CreateBlockInfo(LEVEL_ID).GetBlockNew((x, y, z), self.dim) or {}).get("name")
        if block_id is None or not self.can_mine_block(block_id):
            return False
        else:
            self._fast_skiped = True
            return True

    def layer_can_skip(self, layer):
        # type: (int) -> bool
        area = CF.CreateBlock(LEVEL_ID).GetBlockPaletteBetweenPos(self.dim, (
                self.mining_min_x,
                layer,
                self.mining_min_z,
            ), (
                self.mining_max_x,
                layer,
                self.mining_max_z,
            ))
        if area is None:
            return True
        ids_and_auxs = area.SerializeBlockPalette()["common"].keys()  # pyright: ignore[reportAttributeAccessIssue]
        return not any(self.can_mine_block(id_aux[0]) for id_aux in ids_and_auxs)

    def update_work_mode(self):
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
        elif not self._fast_skiped:
            work_mode = WorkMode.FAST_SKIP
        else:
            work_mode = WorkMode.WORKING
        self.bdata[K_WORK_MODE] = work_mode

    def init_mine_pos_iterator(self):
        if self.last_scanned_y is not None:
            start_y = self.last_scanned_y
        else:
            start_y = self.mining_min_y
        self.mine_pos_iterator = (
            (x, y, z)
            for y in range(start_y, self.mining_max_y + 1)
            for x in range(self.mining_min_x, self.mining_max_x + 1)
            for z in range(self.mining_min_z, self.mining_max_z + 1)
        )

    def run_once(self):
        x, y, z = self._next_pos
        self.fluids[0].volume -= VOLUME_COST_ONCE
        self._on_reduced_fluid(0, USE_FLUID, VOLUME_COST_ONCE, True)
        block_id = (CF.CreateBlockInfo(LEVEL_ID).GetBlockNew((x, y, z), self.dim) or {}).get("name")
        if block_id is None or not self.can_mine_block(block_id):
            self._fast_skiped = False
            return False
        items = self.mine_and_collect(x, y, z)
        for item in items:
            rest = self.OutputItem(item)
            if rest is not None:
                GetServer().CreateEngineItemEntity(
                    rest.marshal(),
                    self.dim,
                    (self.x, self.y + 1, self.z),
                )
                self.SetDeactiveFlag(flags.DEACTIVE_FLAG_OUTPUT_FULL)
        return True

    def go_next(self):
        if self.mine_pos_iterator is None:
            return False
        try:
            self.set_digging_pos(next(self.mine_pos_iterator))
            self.last_scanned_y = self._next_pos[1]
            return True
        except StopIteration:
            self.mine_pos_iterator = None
            self.mining_finished = True
            self.update_work_mode()
            return False

    def mine_and_collect(self, mx, my, mz):
        # type: (int, int, int) -> list[Item]
        res = CF.CreateBlockInfo(LEVEL_ID).SetBlockNew(
            (mx, my, mz),
            {"name": "minecraft:air", "aux": 0},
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
        )
        items = []  # type: list[Item]
        for entity_id in entity_ids:
            raw_item = CF.CreateItem(LEVEL_ID).GetDroppedItem(entity_id, True)
            res = Item.from_dict(raw_item) if raw_item is not None else None
            if res is None:
                continue
            items.append(res)
            GetServer().DestroyEntity(entity_id)
        return items

    def can_mine_block(self, block_id):
        # type: (str) -> bool
        if block_id in BLOCK_CAN_MINE:
            return True
        elif not block_id.endswith("_ore"):
            return False
        basic_info = block_basic_info_cache.get(block_id)
        if basic_info is None:
            basic_info = block_basic_info_cache[block_id] = BlockBasicInfo.unmarshal(
                CF.CreateBlockInfo(LEVEL_ID).GetBlockBasicInfo(block_id)
            )
        destroy_time = basic_info.destroyTime
        return destroy_time > 0 and destroy_time < 40

    def set_digging_pos(self, pos):
        # type: (tuple[int, int, int]) -> None
        self._next_pos = pos
        self.bdata[K_DIGGING_POS] = list(pos)

    @property
    def mining_finished(self):
        # type: () -> bool
        if self._cached_mining_finished is None:
            self._cached_mining_finished = self.bdata[K_MINING_FINISHED] or False
        return self._cached_mining_finished

    @mining_finished.setter
    def mining_finished(self, value):
        # type: (bool) -> None
        self.bdata[K_MINING_FINISHED] = self._cached_mining_finished = value

    @property
    def last_scanned_y(self):
        # type: () -> int | None
        return self.bdata[K_LAST_SCANNED_Y]

    @last_scanned_y.setter
    def last_scanned_y(self, value):
        # type: (int) -> None
        self.bdata[K_LAST_SCANNED_Y] = value
