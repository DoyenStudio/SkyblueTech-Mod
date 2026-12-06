# coding=utf-8
import math
import traceback

from mod_log import logger

from skybluetech_scripts.tooldelta.general import ServerUninitCallback
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.skybluetech.common.define.facing import FACING_DXYZ, FACING_EN
from skybluetech_scripts.skybluetech.common.define.id_enum.items import Upgraders
from skybluetech_scripts.skybluetech.common.machinery_def.basic.multi_fluid_container import (
    FLUID_VOLUME_EPSILON,
    INFINITY,
)
from skybluetech_scripts.skybluetech.common.misc.auto_ejection_upgrader import (
    ALL_EJECTION_FACES,
    ReadAutoEjectionMask,
    ResolveBitToFaceMap,
)

from ..core.pool import GetLoadedMachine

AUTO_EJECT_RETRY_INTERVAL = 2.0
CREATIVE_FLUID_EJECT_VOLUME = 64000.0
_retry_controllers = set()  # type: set[_BaseAutoEjectionController]
_retry_timer = None
_active_fluid_eject_machines = set()


def _ensure_retry_timer():
    global _retry_timer
    if _retry_timer is None and _retry_controllers:
        _retry_timer = CF.CreateGame(LEVEL_ID).AddTimer(
            AUTO_EJECT_RETRY_INTERVAL, _tick_retries
        )


def _cancel_retry_timer():
    global _retry_timer
    if _retry_timer is not None:
        CF.CreateGame(LEVEL_ID).CancelTimer(_retry_timer)
        _retry_timer = None


def _tick_retries():
    global _retry_timer
    _retry_timer = None
    if not _retry_controllers:
        return
    for ctrl in list(_retry_controllers):
        machine = ctrl.machine
        if (
            not ctrl._retry_queued
            or not ctrl.has_targets()
            or GetLoadedMachine(machine.dim, machine.x, machine.y, machine.z) is not machine
        ):
            ctrl._retry_queued = False
            _retry_controllers.discard(ctrl)
            continue
        try:
            ctrl.retry_eject()
        except Exception:
            logger.error(traceback.format_exc())
    if _retry_controllers:
        _ensure_retry_timer()


@ServerUninitCallback()
def _clear_retries():
    for ctrl in list(_retry_controllers):
        ctrl._retry_queued = False
    _retry_controllers.clear()
    _active_fluid_eject_machines.clear()
    _cancel_retry_timer()


class _BaseAutoEjectionController(object):
    __slots__ = ("machine", "mask", "targets", "_face_map", "_retry_queued")
    upgrader_id = ""
    allowed_faces_attr = ""

    def __init__(self, machine):
        self.machine = machine
        self.mask = 0
        self.targets = ()  # type: tuple[tuple[int, tuple[int, int, int]], ...]
        self._face_map = None  # type: tuple[int, int, int, int, int, int] | None
        self._retry_queued = False

    def has_targets(self):
        # type: () -> bool
        return bool(self.targets)

    def _update_targets(self, has_upgrader, mask=None):
        # type: (bool, int | None) -> None
        if not has_upgrader:
            self.mask = 0
            self.targets = ()
            self.cancel_retry()
            return
        if mask is None:
            mask = self._scan_mask_from_slots()
        self.mask = mask
        if not mask:
            self.targets = ()
            self.cancel_retry()
            return
        machine = self.machine
        face_map = self._get_face_map()
        allowed = getattr(machine, self.allowed_faces_attr, None)
        x, y, z = machine.x, machine.y, machine.z
        targets = []
        for bit in range(6):
            if not (mask & (1 << bit)):
                continue
            face = face_map[bit]
            if allowed is not None and face not in allowed:
                continue
            dx, dy, dz = FACING_DXYZ[face]
            targets.append((face, (x + dx, y + dy, z + dz)))
        self.targets = tuple(targets)
        if not self.targets:
            self.cancel_retry()

    def schedule_retry(self):
        # type: () -> None
        if self._retry_queued or not self.has_targets():
            return
        self._retry_queued = True
        _retry_controllers.add(self)
        _ensure_retry_timer()

    def cancel_retry(self):
        # type: () -> None
        if not self._retry_queued:
            return
        self._retry_queued = False
        _retry_controllers.discard(self)
        if not _retry_controllers:
            _cancel_retry_timer()

    def retry_eject(self):
        # type: () -> None
        raise NotImplementedError

    def _get_face_map(self):
        # type: () -> tuple[int, int, int, int, int, int]
        face_map = self._face_map
        if face_map is not None:
            return face_map
        machine = self.machine
        states = CF.CreateBlockState(LEVEL_ID).GetBlockStates(machine.xyz, machine.dim)
        face_map = ResolveBitToFaceMap(states)
        if states is not None:
            self._face_map = face_map
        return face_map

    def _scan_mask_from_slots(self):
        # type: () -> int
        machine = self.machine
        target_id = self.upgrader_id
        for i in range(
            machine.upgrade_slot_start, machine.upgrade_slot_start + machine.upgrade_slots
        ):
            item = machine.GetSlotItem(i, get_user_data=False)
            if item is not None and item.id == target_id:
                full_item = machine.GetSlotItem(i, get_user_data=True)
                return ReadAutoEjectionMask(
                    full_item.userData if full_item is not None else None
                )
        return ALL_EJECTION_FACES


class AutoEjectionController(_BaseAutoEjectionController):
    """管理单台机器的物品自动弹出目标面缓存与容器满时的 2s 重试。"""

    __slots__ = ()
    upgrader_id = Upgraders.GENERIC_AUTO_EJECTION
    allowed_faces_attr = "auto_eject_allowed_faces"

    def on_loaded(self):
        # type: () -> None
        if self.targets and self._has_output_items():
            self.schedule_retry()

    def on_output_slot_update(self, slot):
        # type: (int) -> None
        if (
            self._retry_queued
            and slot in self.machine.item_output_slots
            and not self._has_output_items()
        ):
            self.cancel_retry()

    def update(self, has_upgrader, mask=None):
        # type: (bool, int | None) -> None
        self._update_targets(has_upgrader, mask)

    def retry_eject(self):
        # type: () -> None
        self.eject(self.machine.item_output_slots, check_all_outputs=True)

    def eject(self, slots, check_all_outputs=False):
        # type: (list[int] | tuple[int, ...], bool) -> bool
        targets = self.targets
        if not targets:
            return False
        from ...transmitters.item_pipe.logic import PushItemToGenericContainerEasy

        machine = self.machine
        cleared_space = False
        has_remaining = False
        dim = machine.dim
        output_slots = machine.item_output_slots
        for slot in slots:
            if slot not in output_slots or machine.InUpgradeSlot(slot):
                continue
            item = machine.GetSlotItem(slot, get_user_data=True)
            if item is None:
                continue
            orig_count = item.count
            rest = item
            for face, target_pos in targets:
                rest = PushItemToGenericContainerEasy(
                    dim,
                    target_pos,
                    face,
                    rest,
                )
                if rest is None:
                    break
            if rest is None or rest.count < orig_count:
                if machine.SetSlotItem(slot, rest):
                    cleared_space = True
                    if rest is not None:
                        has_remaining = True
                else:
                    has_remaining = True
            else:
                has_remaining = True
        if has_remaining:
            self.schedule_retry()
        elif self._retry_queued and (
            check_all_outputs
            or slots is output_slots
            or not self._has_output_items()
        ):
            self.cancel_retry()
        return cleared_space

    def _has_output_items(self):
        # type: () -> bool
        machine = self.machine
        for slot in machine.item_output_slots:
            if (
                not machine.InUpgradeSlot(slot)
                and machine.GetSlotItem(slot, get_user_data=False) is not None
            ):
                return True
        return False


class FluidAutoEjectionController(_BaseAutoEjectionController):
    """管理单台机器的流体自动弹出目标面缓存与容器满时的 2s 重试。"""

    __slots__ = ("_slot_targets", "_blocked_slots")
    upgrader_id = Upgraders.GENERIC_AUTO_EJECTION_FLUID
    allowed_faces_attr = "fluid_auto_eject_allowed_faces"

    def __init__(self, machine):
        _BaseAutoEjectionController.__init__(self, machine)
        self._slot_targets = None  # type: dict[int, tuple[tuple[int, tuple[int, int, int]], ...]] | None
        self._blocked_slots = 0

    def has_targets(self):
        # type: () -> bool
        if not self.targets:
            return False
        return self._slot_targets is None or bool(self._slot_targets)

    def on_loaded(self):
        # type: () -> None
        if not self.has_targets():
            return
        if getattr(self.machine, "fluids", None) is None or self._has_output_fluids():
            self.schedule_retry()

    def on_added_fluid(self, slot, is_final):
        # type: (int, bool) -> None
        if (
            not is_final
            or slot not in self.machine.fluid_output_slots
            or not self.has_targets()
        ):
            return
        self.eject(self.machine.fluid_output_slots)

    def on_reduced_fluid(self, slot, is_final):
        # type: (int, bool) -> None
        if (
            not is_final
            or not self._retry_queued
            or self.machine in _active_fluid_eject_machines
        ):
            return
        if slot in self.machine.fluid_output_slots and not self._has_output_fluids():
            self.cancel_retry()

    def update(self, has_upgrader, mask=None):
        # type: (bool, int | None) -> None
        self._update_targets(has_upgrader, mask)
        self.refresh_slot_targets()

    def refresh_slot_targets(self):
        # type: () -> None
        machine = self.machine
        self._blocked_slots = 0
        if not self.targets:
            self._slot_targets = None
            self.cancel_retry()
            return
        if machine.fluid_output_slots_by_face is None:
            self._slot_targets = None
            return
        slot_targets = {}  # type: dict[int, list[tuple[int, tuple[int, int, int]]]]
        for face, target_pos in self.targets:
            rel_face = machine.GetRelativeFacing(FACING_EN[face])
            for slot in machine.GetFluidOutputSlotsForFace(rel_face):
                slot_targets.setdefault(slot, []).append((face, target_pos))
        self._slot_targets = {
            slot: tuple(entries) for slot, entries in slot_targets.items()
        }
        if not self._slot_targets:
            self.cancel_retry()

    def retry_eject(self):
        # type: () -> None
        self.eject(self.machine.fluid_output_slots, check_all_outputs=True, force=True)

    def eject(self, slots, check_all_outputs=False, force=False):
        # type: (list[int] | tuple[int, ...], bool, bool) -> bool
        if not self.has_targets():
            return False
        machine = self.machine
        fluids = getattr(machine, "fluids", None)
        if not fluids:
            return False
        if _active_fluid_eject_machines:
            if machine not in _active_fluid_eject_machines:
                self.schedule_retry()
            return False
        from ...transmitters.fluid_pipe.logic import PushFluidToFluidContainerEasy

        _active_fluid_eject_machines.add(machine)
        try:
            ejected = False
            has_remaining = False
            dim = machine.dim
            output_slots = machine.fluid_output_slots
            slot_targets = self._slot_targets
            default_targets = self.targets
            for slot in slots:
                if slot not in output_slots:
                    continue
                targets = (
                    default_targets
                    if slot_targets is None
                    else slot_targets.get(slot)
                )
                if not targets:
                    continue
                fluid = fluids.get(slot)
                if (
                    fluid is None
                    or fluid.fluid_id is None
                    or fluid.volume <= FLUID_VOLUME_EPSILON
                ):
                    self._blocked_slots &= ~(1 << slot)
                    continue
                if not force and (self._blocked_slots & (1 << slot)):
                    has_remaining = True
                    continue
                fluid_id = fluid.fluid_id
                is_infinite = fluid.max_volume == INFINITY or math.isinf(fluid.volume)
                push_vol = CREATIVE_FLUID_EJECT_VOLUME if is_infinite else fluid.volume
                rest = push_vol
                for face, target_pos in targets:
                    _, rest = PushFluidToFluidContainerEasy(
                        dim,
                        target_pos,
                        face,
                        fluid_id,
                        rest,
                    )
                    if rest <= FLUID_VOLUME_EPSILON:
                        rest = 0.0
                        break
                moved = push_vol - rest
                if moved > FLUID_VOLUME_EPSILON:
                    if not is_infinite:
                        fluid.volume -= moved
                    machine._on_reduced_fluid(slot, fluid_id, moved, True)
                    ejected = True
                still_has_fluid = is_infinite or (
                    fluid.fluid_id is not None and fluid.volume > FLUID_VOLUME_EPSILON
                )
                if still_has_fluid:
                    has_remaining = True
                    self._blocked_slots |= 1 << slot
                else:
                    self._blocked_slots &= ~(1 << slot)
            if has_remaining:
                self.schedule_retry()
            elif self._retry_queued and (
                check_all_outputs
                or slots is output_slots
                or not self._has_output_fluids()
            ):
                self.cancel_retry()
            return ejected
        finally:
            _active_fluid_eject_machines.discard(machine)

    def _has_output_fluids(self):
        # type: () -> bool
        machine = self.machine
        fluids = getattr(machine, "fluids", None)
        if not fluids:
            return False
        slot_targets = self._slot_targets
        for slot in machine.fluid_output_slots:
            if slot_targets is not None and not slot_targets.get(slot):
                continue
            fluid = fluids.get(slot)
            if (
                fluid is not None
                and fluid.fluid_id is not None
                and fluid.volume > FLUID_VOLUME_EPSILON
            ):
                return True
        return False
