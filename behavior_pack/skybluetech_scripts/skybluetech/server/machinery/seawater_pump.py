# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID

from skybluetech_scripts.skybluetech.common.define.id_enum import (
    Machinery,
    SeawaterReservoir,
)
from skybluetech_scripts.skybluetech.common.events.machinery.seawater_pump import SeawaterPumpModeRequest
from skybluetech_scripts.skybluetech.common.machinery_def.seawater_pump import (
    K_OUTPUT_MODE,
    K_WATER_BLOCK_COUNT,
    MAX_FLUID_VOLUME,
    MIN_WATER_RATIO,
    OUTPUT_MODE_FLUIDS,
    RUNNING_POWER,
    STORE_RF_MAX,
    STRUCTURE_PALETTE,
    WATER_SCAN_HEIGHT,
    WATER_SCAN_RADIUS,
    WATER_SCAN_VOLUME,
    get_output_mode,
    get_output_per_tick,
)
from skybluetech_scripts.skybluetech.server.machinery.basic import (
    GUIControl,
    MultiBlockStructure,
    MultiblockPortBindings,
    MultiFluidContainer,
    OperationListener,
)
from skybluetech_scripts.skybluetech.server.machinery.core import RegisterMachine
from skybluetech_scripts.skybluetech.server.machinery.interfaces import EnergyInputInterface
from skybluetech_scripts.skybluetech.server.machinery.utils.achievement import (
    BUILD_SEAWATER_PUMP,
)


EnergyInputInterface.AddExtraMachineId(SeawaterReservoir.IO_ENERGY)


@RegisterMachine
class SeawaterPump(MultiblockPortBindings, OperationListener, GUIControl, MultiBlockStructure, MultiFluidContainer):
    block_name = Machinery.SEAWATER_PUMP
    use_global_tick = True
    store_rf_max = STORE_RF_MAX
    structure_palette = STRUCTURE_PALETTE
    functional_block_ids = {SeawaterReservoir.IO_ENERGY}
    fluid_slot_max_volumes = {0: MAX_FLUID_VOLUME}
    fluid_input_slots = ()
    fluid_output_slots = (0,)
    fluid_io_mode = (1, 1, 1, 1, 1, 1)
    allow_player_use_bucket_push = False

    def __init__(self, dim, x, y, z, block_entity_data):
        super(SeawaterPump, self).__init__(dim, x, y, z, block_entity_data)
        # 放置时扫描一次并保存水量；重载直接恢复产率，不重新扫描环境。
        water_count = int(max(0, min(
            WATER_SCAN_VOLUME, self.bdata[K_WATER_BLOCK_COUNT] or 0
        )))
        self._water_count = water_count
        self._output_per_tick = get_output_per_tick(water_count)
        self.handler.SubscribeOnPlaced(self._seawater_pump_on_placed)
        self.handler.SubscribeOnSlowTicking(self._seawater_pump_on_ticking)
        self.handler.SubscribeOnStructureChanged(self._seawater_pump_on_structure_changed)
        self.handler.SubscribeOnUnload(self._unbind_ports)

    @property
    def output_mode(self):
        return get_output_mode(self.bdata[K_OUTPUT_MODE])

    def set_output_mode(self, mode):
        if type(mode) is not int or not 0 <= mode < len(OUTPUT_MODE_FLUIDS):
            return False
        if mode == self.output_mode:
            return True
        self.handler.FlushSlowTicks()
        if self.fluids[0].volume > 0:
            return False
        self.bdata[K_OUTPUT_MODE] = mode
        self.CallSync()
        return True

    def _seawater_pump_on_placed(self, _):
        # 包含泵所在的顶层，X/Z 各向两侧延伸 30 格，Y 向下延伸 19 格。
        palette = CF.CreateBlock(LEVEL_ID).GetBlockPaletteBetweenPos(
            self.dim,
            (
                self.x - WATER_SCAN_RADIUS,
                self.y - WATER_SCAN_HEIGHT + 1,
                self.z - WATER_SCAN_RADIUS,
            ),
            (
                self.x + WATER_SCAN_RADIUS,
                self.y,
                self.z + WATER_SCAN_RADIUS,
            ),
            eliminateAir=False,
        )
        water_count = 0
        if palette is not None:
            # 不指定 aux，合计所有水位的静水和流水方块。
            water_count = (
                palette.GetBlockCountInBlockPalette("minecraft:water")
                + palette.GetBlockCountInBlockPalette("minecraft:flowing_water")
            )
        # 范围内最多 74420 格，显式转为 Python int 后再写入方块实体数据。
        water_count = int(max(0, min(WATER_SCAN_VOLUME, water_count)))
        self._water_count = self.bdata[K_WATER_BLOCK_COUNT] = water_count
        self._output_per_tick = get_output_per_tick(water_count)

    def GetEnergyTransferLimits(self, period_ticks):
        self.handler.FlushSlowTicks()
        return super(SeawaterPump, self).GetEnergyTransferLimits(period_ticks)

    def AddPower(self, rf):
        self.handler.FlushSlowTicks()
        return super(SeawaterPump, self).AddPower(rf)

    def GetFluidOutputSlotsForFace(self, relative_face):
        self.handler.FlushSlowTicks()
        return super(SeawaterPump, self).GetFluidOutputSlotsForFace(relative_face)

    def on_player_interact_with_bucket(self, player_id, test=False):
        self.handler.FlushSlowTicks()
        return super(SeawaterPump, self).on_player_interact_with_bucket(player_id, test)

    def _seawater_pump_on_ticking(self, elapsed_ticks):
        if not self.StructureFinished() or not self.IsActive():
            return
        if self._water_count < WATER_SCAN_VOLUME * MIN_WATER_RATIO:
            return
        tank = self.fluids[0]
        fluid_id = OUTPUT_MODE_FLUIDS[self.output_mode]
        if tank.isFull() or tank.fluid_id not in (None, fluid_id):
            return
        ticks = min(elapsed_ticks, int(self.store_rf // RUNNING_POWER))
        if ticks <= 0:
            return
        # 产率可能为小数；在局部变量中沿用逐刻浮点加法，避免临近满槽多扣一刻。
        volume = tank.volume
        capacity = tank.max_volume
        for step in range(1, ticks + 1):
            volume += min(self._output_per_tick, capacity - volume)
            if volume >= capacity:
                ticks = step
                break
        self.ReducePower(RUNNING_POWER * ticks)
        if volume > tank.volume:
            self.OutputFluid(fluid_id, volume - tank.volume, 0, True)

    def _seawater_pump_on_structure_changed(self, ok):
        # type: (bool) -> None
        self._unbind_ports()
        if ok:
            self._bind_ports(self.GetAllMachines(EnergyInputInterface, SeawaterReservoir.IO_ENERGY))
            BUILD_SEAWATER_PUMP.finish(self.GetOwner())


@SeawaterPump.ForOperation(SeawaterPumpModeRequest)
def on_seawater_pump_mode(event, machine):
    if not machine.ui_sync.PlayerInSync(event.player_id):
        return
    pos = CF.CreatePos(event.player_id).GetFootPos()
    if pos is not None and sum((a - b - 0.5) ** 2 for a, b in zip(pos, machine.xyz)) <= 64:
        machine.set_output_mode(event.mode)
