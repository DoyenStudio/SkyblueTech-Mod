# coding=utf-8
from skybluetech_scripts.tooldelta.internal import GetServer
from skybluetech_scripts.tooldelta.utils.timer import ExecLater

from skybluetech_scripts.tooldelta.define.item import Item
from skybluetech_scripts.tooldelta.events.server import ServerBlockUseEvent

from ...common.define.id_enum import Machinery
from ...common.define.tag_enum import BatteryTag
from ...common.events.machinery.battery_matrix import (
    BatteryMatrixActionRequest,
    BatteryMatrixCheckCoreBatterysRequest,
    BatteryMatrixPopBatteryRequest,
    BatteryMatrixStatesUpdate,
    BatteryMatrixStoreBatteryRequest,
)
from ...common.machinery_def.battery_matrix import (
    IO_ENERGY_INPUT,
    IO_ENERGY_OUTPUT,
    K_ENABLE_INPUT,
    K_ENABLE_OUTPUT,
    K_INPUT_POWER,
    K_OUTPUT_POWER,
    K_RF_MAX,
    K_STORE_RF,
    STRUCTURE_PALETTE,
    STRUCTURE_REQUIRE_BLOCKS,
)
from .basic import (
    GUIControl,
    ItemContainer,
    MultiBlockStructure,
    MultiblockPortBindings,
    OperationListener,
    WorkRenderer,
)
from .core import RegisterMachine
from .battery_matrix_core import BatteryMatrixCore
from .interfaces import EnergyInputInterface, EnergyOutputInterface

EnergyInputInterface.AddExtraMachineId(IO_ENERGY_INPUT)
EnergyOutputInterface.AddExtraMachineId(IO_ENERGY_OUTPUT)


@RegisterMachine
class BatteryMatrix(
    MultiblockPortBindings,
    WorkRenderer,
    OperationListener,
    MultiBlockStructure,
    ItemContainer,
    GUIControl,
):
    block_name = Machinery.BATTERY_MATRIX_CONTROLLER
    use_global_tick = True
    store_rf_max = 100000
    item_input_slots = (0, 1, 2, 3, 4, 5, 6)
    item_output_slots = (0, 1, 2, 3, 4, 5, 6)
    structure_palette = STRUCTURE_PALETTE
    functional_block_ids = set(STRUCTURE_REQUIRE_BLOCKS)

    def __init__(self, dim, x, y, z, block_entity_data):
        super(BatteryMatrix, self).__init__(dim, x, y, z, block_entity_data)
        self._last_rf_provided = 0
        self._last_input = 0
        self._last_output = 0
        self._sum_input = 0
        self._sum_output = 0
        self._synced_stats = {}
        self.handler.SubscribeOnSlowTicking(self._battery_matrix_on_ticking)
        self.handler.SubscribeOnPeriodicTicking(self._sample_power, 20)
        self.handler.SubscribeOnClick(self._battery_matrix_on_click)
        self.handler.SubscribeOnSync(self._battery_matrix_on_sync)
        self.handler.SubscribeOnStructureChanged(self._battery_matrix_on_structure_changed)
        self.handler.SubscribeOnUnload(self._unbind_ports)
        self.CallSync()

    def _battery_matrix_on_ticking(self, elapsed_ticks):
        if self.IsActive() and self.StructureFinished():
            core = self.TryGetLoadedMachine(BatteryMatrixCore)
            if core is not None:
                core.core_tick()

    def _sample_power(self):
        self._sum_input = self._last_input
        self._sum_output = self._last_output
        self._last_input = 0
        self._last_output = 0
        if self.IsActive() and self.StructureFinished():
            core = self.TryGetLoadedMachine(BatteryMatrixCore)
            if core is not None:
                core.gen_update_event().sendMulti(self.ui_sync.GetPlayersInSync())
        self.CallSync()

    def _battery_matrix_on_click(self, event, extra_datas=None):
        # type: (ServerBlockUseEvent, dict | None) -> None
        ExecLater(
            0.1,
            lambda: BatteryMatrixStatesUpdate(
                self.enable_input, self.enable_output
            ).send(event.playerId),
        )

    def _battery_matrix_on_sync(self):
        core = self.TryGetLoadedMachine(BatteryMatrixCore) if self.StructureFinished() else None
        stats = {
            K_STORE_RF: float(core.calculate_core_store_rf()) if core else 0.0,
            K_RF_MAX: float(core.calculate_core_store_rf_max()) if core else 1.0,
            K_INPUT_POWER: self._sum_input / 20.0,
            K_OUTPUT_POWER: self._sum_output / 20.0,
        }
        for key, value in stats.items():
            if self._synced_stats.get(key) != value:
                self.bdata[key] = value
                self._synced_stats[key] = value


    def _battery_matrix_on_structure_changed(self, ok):
        # type: (bool) -> None
        self._unbind_ports()
        if ok:
            self.connect_ios()
        self.CallSync()

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        results = (
            ItemContainer.IsValidInput(self, slot, item),
            self._battery_matrix_is_valid_input(slot, item),
        )
        return all(results)

    def _battery_matrix_is_valid_input(self, slot, item):
        # type: (int, Item) -> bool
        return BatteryTag.COMMON in item.GetBasicInfo().tags

    def GetEnergyTransferLimits(self, period_ticks):
        if self.GetStructureDestroyFlag() != 0:
            return 0, 0
        core = self.get_core()
        if core is None:
            return 0, 0
        incoming = sum(min(max(0, int(slot.store_rf_max - slot.store_rf)),
                           int(slot.input_power * period_ticks // 5)) for slot in core.slots)
        outgoing = sum(min(max(0, int(slot.store_rf)),
                           int(slot.output_power * period_ticks // 5)) for slot in core.slots)
        return incoming, outgoing

    def AddPower(self, rf):
        # type: (int) -> tuple[bool, int]
        if self.GetStructureDestroyFlag() != 0:
            return False, rf
        if not self.enable_input:
            return False, rf
        power_overflow = self.get_core().add_energy(rf)
        self._last_input += rf - power_overflow
        self.CallSync()
        return power_overflow != rf, power_overflow

    def TakeoutPower(self, rf):
        # type: (int) -> int
        if self.IsActive() and self.enable_output:
            return int(self.provide_energy(rf))
        else:
            return 0

    def GivebackPower(self, rf):
        # type: (int) -> None
        self.recv_energy_return(rf)

    def connect_ios(self):
        inputs = self.GetAllMachines(EnergyInputInterface, IO_ENERGY_INPUT)
        outputs = self.GetAllMachines(EnergyOutputInterface, IO_ENERGY_OUTPUT)
        self._bind_ports(inputs + outputs)

    def push_batteries_to_core(self):
        if self.GetStructureDestroyFlag() != 0:
            return
        slotitems = self.GetInputSlotItems(get_user_data=True)
        core = self.get_core()
        for slot, item in slotitems.items():
            if item is None:
                continue
            ok = core.add_battery(item)
            if ok:
                self.SetSlotItem(slot, None)
            else:
                break
        self.CallSync()
        core.gen_update_event().sendMulti(self.ui_sync.GetPlayersInSync())

    def pop_battery_from_core(self, index):
        # type: (int) -> None
        if self.GetStructureDestroyFlag() != 0:
            return
        slotitems = self.GetInputSlotItems(get_user_data=False)
        if not any(slotitems.get(i) is None for i in self.item_input_slots):
            return
        core = self.get_core()
        if index >= len(core.slots) or index < 0:
            return
        battery_item = core.pop_battery(index)
        if battery_item is None:
            return
        res = self.OutputItem(battery_item)
        if res is not None:
            # cannot happen
            GetServer().CreateEngineItemEntity(res.marshal(), self.dim, (self.x, self.y, self.z))
        self.CallSync()
        core.gen_update_event().sendMulti(self.ui_sync.GetPlayersInSync())

    def provide_energy(self, max_rf=None):
        # type: (int | None) -> int
        core = self.get_core()
        rf_out = core.output_energy(max_rf)
        self._last_rf_provided = rf_out
        return rf_out

    def recv_energy_return(self, rf):
        # type: (int) -> None
        if self.GetStructureDestroyFlag() != 0:
            return
        self.get_core().add_energy(rf, from_overflow=True)
        # 多个输出口各走各的 TakeoutPower/GivebackPower 配对, 用后即清, 免得把上一次的
        # 取电量算到这一次的统计里。
        self._last_output += self._last_rf_provided - rf
        self._last_rf_provided = 0

    def get_core(self):
        return self.GetLoadedMachine(BatteryMatrixCore, None)

    def set_enable_input(self, value):
        if not isinstance(value, bool):
            return
        self.enable_input = value

    def set_enable_output(self, value):
        if not isinstance(value, bool):
            return
        self.enable_output = value

    @property
    def enable_input(self):
        # type: () -> bool
        res = self.bdata[K_ENABLE_INPUT]
        if res is None:
            self.bdata[K_ENABLE_INPUT] = res = True
        return res

    @enable_input.setter
    def enable_input(self, value):
        # type: (bool) -> None
        self.bdata[K_ENABLE_INPUT] = value

    @property
    def enable_output(self):
        # type: () -> bool
        res = self.bdata[K_ENABLE_OUTPUT]
        if res is None:
            self.bdata[K_ENABLE_OUTPUT] = res = True
        return res

    @enable_output.setter
    def enable_output(self, value):
        # type: (bool) -> None
        self.bdata[K_ENABLE_OUTPUT] = value


@BatteryMatrix.ForOperation(BatteryMatrixActionRequest)
def onRequest(event, machine):
    # type: (BatteryMatrixActionRequest, BatteryMatrix) -> None
    if event.op == event.OPERATION_INPUT:
        machine.set_enable_input(event.value)
    elif event.op == event.OPERATION_OUTPUT:
        machine.set_enable_output(event.value)
    machine.CallSync()


@BatteryMatrix.ForOperation(BatteryMatrixCheckCoreBatterysRequest)
def onRecvCheckRequest(event, machine):
    # type: (BatteryMatrixCheckCoreBatterysRequest, BatteryMatrix) -> None
    machine.get_core().gen_update_event(first=True).send(event.player_id)


@BatteryMatrix.ForOperation(BatteryMatrixPopBatteryRequest)
def onRecvPopRequest(event, machine):
    # type: (BatteryMatrixPopBatteryRequest, BatteryMatrix) -> None
    machine.pop_battery_from_core(event.index)


@BatteryMatrix.ForOperation(BatteryMatrixStoreBatteryRequest)
def onRecvStoreRequest(event, machine):
    # type: (BatteryMatrixStoreBatteryRequest, BatteryMatrix) -> None
    machine.push_batteries_to_core()
