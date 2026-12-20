# coding=utf-8
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.internal import GetServer
from collections import deque


from skybluetech_scripts.tooldelta.define.item import Item

from .basic.item_container import ItemContainer
from ...common.define.id_enum import Machinery, Upgraders
from ...common.machinery_def.forester import STORE_RF_MAX, ForesterUtils
from .basic import (
    BaseSpeedControl,
    GUIControl,
    UpgradeControl,
)
from .core import RegisterMachine

DXZ = 8
DY = 32
Y_OFFSET = 2
DX_EXPANDED = 20
DY_EXPANDED = 128
SEED_RADIUS = 2

ALL_NEIGHBOUR_BLOCKS_ENUM = [
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if (dx, dy, dz) != (0, 0, 0)
]
# 按入队方向只保留父节点 3×3×3 范围外的邻居，顺序不变，以免改变首个原木的选择。
FORWARD_NEIGHBOURS = {
    (dx, dy, dz): tuple(
        (nx, ny, nz)
        for nx, ny, nz in ALL_NEIGHBOUR_BLOCKS_ENUM
        if abs(dx + nx) > 1 or abs(dy + ny) > 1 or abs(dz + nz) > 1
    )
    for dx, dy, dz in ALL_NEIGHBOUR_BLOCKS_ENUM
}
DIRECT_NEIGHBOUR_BLOCKS_ENUM = (
    (1, 0, 0),
    (-1, 0, 0),
    (0, 1, 0),
    (0, -1, 0),
    (0, 0, 1),
    (0, 0, -1),
)


@RegisterMachine
class Forester(UpgradeControl, GUIControl):
    block_name = Machinery.FORESTER
    use_global_tick = True
    store_rf_max = STORE_RF_MAX
    running_power = 80
    origin_process_ticks = 20 * 5
    item_input_slots = ()
    item_output_slots = tuple(range(24))
    upgrade_slot_start = 24
    upgrade_slots = 4
    allow_upgraders = frozenset({
        Upgraders.BASIC_ENERGY_UPGRADER,
        Upgraders.GENERIC_AUTO_EJECTION, 
        Upgraders.GENERIC_EXPANSION_UPGRADER,
    })

    def __init__(self, dim, x, y, z, block_entity_data):
        super(Forester, self).__init__(dim, x, y, z, block_entity_data)
        self.handler.SubscribeOnTicking(self._forester_on_ticking)

    def _forester_on_ticking(self):
        # 1t 内如果处理多次任务会导致卡顿
        # 直接忽略 1t 内任务的多次处理
        if BaseSpeedControl.ProcessOnce(self) and self.PowerEnough():
            self.run_once()

    def IsValidInput(self, slot, item):
        # type: (int, Item) -> bool
        results = (
            ItemContainer.IsValidInput(self, slot, item),
            UpgradeControl.IsValidInput(self, slot, item),
            self._forester_is_valid_input(slot, item),
        )
        return all(results)

    def _forester_is_valid_input(self, slot, item):
        # type: (int, Item) -> bool
        if self.InUpgradeSlot(slot):
            return UpgradeControl.IsValidInput(self, slot, item)
        return True

    def _get_dxz(self):
        # type: () -> int
        if self.HasUpgrader(Upgraders.GENERIC_EXPANSION_UPGRADER):
            return DX_EXPANDED
        return DXZ

    def _get_dy(self):
        # type: () -> int
        if self.HasUpgrader(Upgraders.GENERIC_EXPANSION_UPGRADER):
            return DY_EXPANDED
        return DY


    def run_once(self):
        ok = self.collect_tree()
        if not ok:
            return False
        dxz = self._get_dxz()
        entity_ids = (
            CF.CreateGame(LEVEL_ID).GetEntitiesInSquareArea(
                None,
                (self.x - dxz, self.y + Y_OFFSET, self.z - dxz),
                (self.x + dxz + 1, self.y + Y_OFFSET + self._get_dy() + 1, self.z + dxz + 1),
                self.dim,
            )
            or []
        )
        items = []
        for entity_id in entity_ids:
            raw_item = CF.CreateItem(LEVEL_ID).GetDroppedItem(entity_id, True)
            if raw_item is None:
                continue
            items.append(Item.from_dict(raw_item))
            GetServer().DestroyEntity(entity_id)
        for item in items:
            item_rest = self.OutputItem(item)
            if item_rest is not None:
                GetServer().CreateEngineItemEntity(
                    item_rest.marshal(),
                    self.dim,
                    (self.x, self.y - 1, self.z),
                )
        return True

    def collect_tree(self):
        main_log_block, logs, leaves, bee_nests = forester_bfs(
            self.dim,
            self.x,
            self.y + Y_OFFSET,
            self.z,
            self._get_dxz(),
            self._get_dy(),
            self._get_dxz(),
        )
        sapling_id = ForesterUtils.GetSaplingId(main_log_block)
        if len(logs) + len(leaves) < 10:
            return False
        set_block = CF.CreateBlockInfo(LEVEL_ID).SetBlockNew
        for x, y, z in logs:
            if not self.PowerEnough():
                return True
            self.ReducePower()
            set_block(
                (x, y, z),
                {"name": "minecraft:air", "aux": 0},
                1,
                dimensionId=self.dim,
            )
            if y == self.y + Y_OFFSET:
                set_block(
                    (x, y, z),
                    {"name": sapling_id, "aux": 0},
                    0,
                    dimensionId=self.dim,
                )
            if bee_nests:
                for dx, dy, dz in DIRECT_NEIGHBOUR_BLOCKS_ENUM:
                    bee_pos = (x + dx, y + dy, z + dz)
                    if bee_pos in bee_nests:
                        bee_nests.discard(bee_pos)
                        set_block(
                            bee_pos,
                            {"name": "minecraft:air", "aux": 0},
                            1,
                            dimensionId=self.dim,
                        )
        for x, y, z in leaves:
            set_block(
                (x, y, z),
                {"name": "minecraft:air", "aux": 0},
                1,
                dimensionId=self.dim,
            )
        return True

    def can_output(self, expected_output_item_id, output_slot_item):
        # type: (str, Item | None) -> bool
        return output_slot_item is None or (
            output_slot_item.newItemName == expected_output_item_id
            and not output_slot_item.StackFull()
        )


def forester_bfs(dim, _x, _y, _z, rx, ry, rz):
    # type: (int, int, int, int, int, int, int) -> tuple[str, set[tuple[int, int, int]], set[tuple[int, int, int]], set[tuple[int, int, int]]]
    walked = set()  # type: set[tuple[int, int, int]]
    found_logs = set()  # type: set[tuple[int, int, int]]
    found_leaves = set()  # type: set[tuple[int, int, int]]
    candidate_bee_nests = set()  # type: set[tuple[int, int, int]]
    get_block = CF.CreateBlockInfo(LEVEL_ID).GetBlockNew
    min_x, max_x = _x - rx, _x + rx
    max_y = _y + ry
    min_z, max_z = _z - rz, _z + rz
    # 同一轮内每种方块只分类一次，None 表示不参与搜索。
    targets = {}
    remainings = deque(
        ((_x + i, _y + 1, _z + j), ALL_NEIGHBOUR_BLOCKS_ENUM)
        for i in range(-SEED_RADIUS, SEED_RADIUS + 1)
        for j in range(-SEED_RADIUS, SEED_RADIUS + 1)
    )
    main_log_block = ""
    while remainings:
        (x, y, z), neighbours = remainings.popleft()
        for dx, dy, dz in neighbours:
            new_x = x + dx
            new_y = y + dy
            new_z = z + dz
            if (
                new_x < min_x
                or new_x > max_x
                or new_y < _y
                or new_y > max_y
                or new_z < min_z
                or new_z > max_z
            ):
                continue
            next_pos = (new_x, new_y, new_z)
            if next_pos in walked:
                continue
            walked.add(next_pos)
            block_id = (get_block(next_pos, dim) or {}).get("name")
            if block_id is None:
                continue
            if block_id not in targets:
                if ForesterUtils.IsLog(block_id):
                    targets[block_id] = found_logs
                    if not main_log_block:
                        main_log_block = block_id
                elif ForesterUtils.IsLeave(block_id):
                    targets[block_id] = found_leaves
                elif ForesterUtils.IsBeeNest(block_id):
                    targets[block_id] = candidate_bee_nests
                else:
                    targets[block_id] = None
            target = targets[block_id]
            if target is None:
                continue
            target.add(next_pos)
            if target is not candidate_bee_nests:
                remainings.append((next_pos, FORWARD_NEIGHBOURS[dx, dy, dz]))
    found_bee_nests = set()  # type: set[tuple[int, int, int]]
    for bx, by, bz in candidate_bee_nests:
        for dx, dy, dz in DIRECT_NEIGHBOUR_BLOCKS_ENUM:
            if (bx + dx, by + dy, bz + dz) in found_logs:
                found_bee_nests.add((bx, by, bz))
                break
    return main_log_block, found_logs, found_leaves, found_bee_nests
