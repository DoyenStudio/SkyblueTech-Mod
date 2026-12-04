# coding=utf-8
from skybluetech_scripts.tooldelta.general import ServerUninitCallback
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.utils.timer import ExecLater

from ...common.define.facing import (
    FACING_EN,
    FACING_EN2NUM,
    NEIGHBOR_BLOCKS_ENUM,
    OPPOSITE_FACING,
)
from ...common.define.id_enum import Machinery
from ...common.machinery_def.fluid_avg_splitter import (
    FLUID_SLOT_MAX_VOLUMES,
    INPUT_SLOT,
    OUTPUT_SLOTS,
)
from ..transmitters.fluid_pipe.logic import is_fluid_pipe
from .basic import MultiFluidContainer
from .core import RegisterMachine
from .core.pool import GetLoadedMachine

_dirty_splitters = set()  # type: set[FluidAvgSplitter]
_flush_scheduled = False


def _mark_splitter_dirty(splitter):
    # type: (FluidAvgSplitter) -> None
    global _flush_scheduled
    _dirty_splitters.add(splitter)
    if not _flush_scheduled:
        _flush_scheduled = True
        ExecLater(0, _flush_dirty_splitters)


def _flush_dirty_splitters():
    # type: () -> None
    global _flush_scheduled
    _flush_scheduled = False
    splitters = list(_dirty_splitters)
    _dirty_splitters.clear()
    for splitter in splitters:
        if (
            GetLoadedMachine(splitter.dim, splitter.x, splitter.y, splitter.z)
            is splitter
        ):
            splitter.clean_dirty()


@ServerUninitCallback()
def _clear_dirty_splitters():
    global _flush_scheduled
    _dirty_splitters.clear()
    _flush_scheduled = False


@RegisterMachine
class FluidAvgSplitter(MultiFluidContainer):
    block_name = Machinery.FLUID_AVG_SPLITTER
    is_non_energy_machine = True
    store_rf_max = 0
    energy_io_mode = (2, 2, 2, 2, 2, 2)
    fluid_io_mode = (-1, -1, -1, -1, -1, -1)
    fluid_input_slots = (INPUT_SLOT,)
    fluid_output_slots = OUTPUT_SLOTS
    fluid_slot_max_volumes = FLUID_SLOT_MAX_VOLUMES

    def __init__(self, dim, x, y, z, block_entity_data):
        super(FluidAvgSplitter, self).__init__(dim, x, y, z, block_entity_data)
        self._dirty = False
        self._reclaiming = False
        self._active_output_slots = ()  # type: tuple[int, ...]
        self.fluid_io_mode = (2, 2, 2, 2, 2, 2)
        self.fluid_input_slots_by_face = {}  # type: dict[str, tuple[int, ...]]
        self.fluid_output_slots_by_face = {}  # type: dict[str, tuple[int, ...]]
        self._refresh_pipe_faces(update_block_states=False)
        self.mark_dirty()
        self.handler.SubscribeOnPlaced(self._on_placed)
        self.handler.SubscribeOnNeighborChanged(self._on_neighbor_changed)
        self.handler.SubscribeOnInvalidateCaches(self._on_invalidate_caches)
        self.handler.SubscribeOnAddedFluid(self._fluid_avg_splitter_on_added_fluid)
        self.handler.SubscribeOnReducedFluid(self._fluid_avg_splitter_on_reduced_fluid)
        self.handler.SubscribeOnDestroy(self._on_unload)
        self.handler.SubscribeOnUnload(self._on_unload)

    def GetRelativeFacing(self, absolute_face):
        # type: (str) -> str | None
        # 本机器无朝向方块状态，直接按绝对面名索引各面的流体输入输出槽位。
        if absolute_face in FACING_EN2NUM:
            return absolute_face
        return None

    def mark_dirty(self):
        # type: () -> None
        if not self._dirty:
            self._dirty = True
            _mark_splitter_dirty(self)

    def clean_dirty(self):
        # type: () -> None
        self._dirty = False
        self._refresh_pipe_faces(update_block_states=True)
        self._try_split_fluid()

    def _on_placed(self, _):
        self._refresh_pipe_faces(update_block_states=True)
        self.mark_dirty()

    def _on_neighbor_changed(self, _):
        self._refresh_pipe_faces(update_block_states=True)
        self.mark_dirty()

    def _on_invalidate_caches(self):
        self._refresh_pipe_faces(update_block_states=True)
        self.mark_dirty()

    def _fluid_avg_splitter_on_added_fluid(self, slot, fluid_id, fluid_volume, is_final):
        # type: (int, str, float, bool) -> None
        if not self._reclaiming and slot == INPUT_SLOT and fluid_volume > 0:
            self.mark_dirty()

    def _fluid_avg_splitter_on_reduced_fluid(self, slot, fluid_id, fluid_volume, is_final):
        # type: (int, str, float, bool) -> None
        if not self._reclaiming and slot in OUTPUT_SLOTS and self.fluids[INPUT_SLOT].volume > 0:
            self.mark_dirty()

    def _on_unload(self):
        self._dirty = False
        _dirty_splitters.discard(self)

    def _inspect_face_pipe(self, facing):
        # type: (int) -> tuple[bool, bool] | None
        dx, dy, dz = NEIGHBOR_BLOCKS_ENUM[facing]
        neighbor_pos = (self.x + dx, self.y + dy, self.z + dz)
        neighbor_name = (
            CF.CreateBlockInfo(LEVEL_ID).GetBlockNew(neighbor_pos, self.dim) or {}
        ).get("name")
        if neighbor_name is None:
            if not CF.CreateChunkSource(LEVEL_ID).CheckChunkState(self.dim, neighbor_pos):
                return None
            return False, False
        if not is_fluid_pipe(neighbor_name):
            return False, False
        pipe_states = CF.CreateBlockState(LEVEL_ID).GetBlockStates(neighbor_pos, self.dim)
        if pipe_states is None:
            return None
        opposite_en = FACING_EN[OPPOSITE_FACING[facing]]
        connected = bool(pipe_states.get("skybluetech:connection_" + opposite_en, False))
        if not connected:
            return False, False
        extracting = bool(pipe_states.get("skybluetech:cable_io_" + opposite_en, False))
        return True, extracting

    def _refresh_pipe_faces(self, update_block_states=True):
        # type: (bool) -> None
        block_state_comp = CF.CreateBlockState(LEVEL_ID)
        machine_states = block_state_comp.GetBlockStates(self.xyz, self.dim) or {}
        state_updates = {}  # type: dict[str, bool]
        new_io_modes = [2, 2, 2, 2, 2, 2]
        new_input_slots_by_face = {}  # type: dict[str, tuple[int, ...]]
        new_output_slots_by_face = {}  # type: dict[str, tuple[int, ...]]
        active_output_slots = []  # type: list[int]
        inactive_confirmed_slots = []  # type: list[int]

        for facing in range(6):
            face_en = FACING_EN[facing]
            conn_key = "skybluetech:connection_" + face_en
            ext_key = "skybluetech:extraction_" + face_en
            inspected = self._inspect_face_pipe(facing)
            if inspected is None:
                connected = bool(machine_states.get(conn_key, False))
                extracting = connected and bool(machine_states.get(ext_key, False))
            else:
                connected, extracting = inspected
                if update_block_states:
                    if (
                        conn_key in machine_states
                        and bool(machine_states.get(conn_key, False)) != connected
                    ):
                        state_updates[conn_key] = connected
                    if (
                        ext_key in machine_states
                        and bool(machine_states.get(ext_key, False)) != extracting
                    ):
                        state_updates[ext_key] = extracting

            slot = OUTPUT_SLOTS[facing]
            if connected and extracting:
                new_io_modes[facing] = 1
                new_output_slots_by_face[face_en] = (slot,)
                active_output_slots.append(slot)
            elif connected:
                new_io_modes[facing] = 0
                new_input_slots_by_face[face_en] = (INPUT_SLOT,)
                if inspected is not None:
                    inactive_confirmed_slots.append(slot)
            else:
                new_io_modes[facing] = 2
                if inspected is not None:
                    inactive_confirmed_slots.append(slot)

        for slot in inactive_confirmed_slots:
            self._reclaim_inactive_output_slot(slot)

        new_io_tuple = tuple(new_io_modes)
        new_active_tuple = tuple(active_output_slots)
        io_changed = (
            new_io_tuple != self.fluid_io_mode
            or new_input_slots_by_face != self.fluid_input_slots_by_face
            or new_output_slots_by_face != self.fluid_output_slots_by_face
        )
        self.fluid_io_mode = new_io_tuple
        self.fluid_input_slots_by_face = new_input_slots_by_face
        self.fluid_output_slots_by_face = new_output_slots_by_face
        self._active_output_slots = new_active_tuple

        if io_changed:
            from .. import transferlib

            transferlib.invalidate()

        if update_block_states and state_updates:
            latest_states = block_state_comp.GetBlockStates(self.xyz, self.dim)
            if latest_states is not None and all(k in latest_states for k in state_updates):
                latest_states.update(state_updates)
                block_state_comp.SetBlockStates(self.xyz, latest_states, self.dim)

    def _reclaim_inactive_output_slot(self, slot):
        # type: (int) -> bool
        # 机器无界面，某面停止抽取时尽量将残留流体退回输入槽以便重新均分。
        output_fluid = self.fluids[slot]
        fluid_id = output_fluid.fluid_id
        volume = output_fluid.volume
        if fluid_id is None or volume <= 0:
            return False
        input_fluid = self.fluids[INPUT_SLOT]
        if not input_fluid.canMerge(fluid_id):
            return False
        free_volume = input_fluid.max_volume - input_fluid.volume
        if free_volume <= 0:
            return False
        moved = min(volume, free_volume)
        if input_fluid.fluid_id is None or input_fluid.volume <= 0:
            input_fluid.fluid_id = fluid_id
        input_fluid.volume += moved
        output_fluid.volume -= moved
        if moved > 0:
            self._reclaiming = True
            try:
                self._on_reduced_fluid(slot, fluid_id, moved, True)
                self._on_added_fluid(INPUT_SLOT, fluid_id, moved, True)
            finally:
                self._reclaiming = False
            return True
        return False

    def _try_split_fluid(self):
        # type: () -> None
        output_slots = self._active_output_slots
        if not output_slots:
            return
        input_fluid = self.fluids[INPUT_SLOT]
        fluid_id = input_fluid.fluid_id
        volume = input_fluid.volume
        if fluid_id is None or volume <= 0:
            return
        output_count = len(output_slots)
        # 按整数 mB 均分，无法整除的余数留在输入槽。
        max_share = int(volume) // output_count
        if max_share <= 0:
            return
        for slot in output_slots:
            output_fluid = self.fluids[slot]
            if (
                output_fluid.fluid_id is not None
                and output_fluid.volume > 0
                and output_fluid.fluid_id != fluid_id
            ):
                return
            free_volume = int(output_fluid.max_volume - output_fluid.volume)
            if free_volume < max_share:
                max_share = free_volume
            if max_share <= 0:
                return
        total_moved = max_share * output_count
        for slot in output_slots:
            output_fluid = self.fluids[slot]
            if output_fluid.fluid_id is None or output_fluid.volume <= 0:
                output_fluid.fluid_id = fluid_id
            output_fluid.volume += max_share
        input_fluid.volume -= total_moved
        self._on_reduced_fluid(INPUT_SLOT, fluid_id, total_moved, True)
        last_index = output_count - 1
        for index, slot in enumerate(output_slots):
            self._on_added_fluid(slot, fluid_id, max_share, index == last_index)
