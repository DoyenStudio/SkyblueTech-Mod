# coding=utf-8
"""仅在游戏服务端调用 run()。使用隔离的管网和存储，不注册事件、不修改世界。"""


def run():
    from skybluetech_scripts.skybluetech.server.transmitters.base.define import (
        BaseNetwork, AP_MODE_INPUT, AP_MODE_OUTPUT,
    )
    from skybluetech_scripts.skybluetech.server.transmitters.base.logic import (
        LogicModule, NEIGHBOR_BLOCKS_ENUM, OPPOSITE_FACING,
    )
    from skybluetech_scripts.skybluetech.server.transmitters.wire.define import WireNetwork
    from skybluetech_scripts.skybluetech.server.transmitters.item_pipe.define import ItemPipeNetwork
    from skybluetech_scripts.skybluetech.server.transmitters.fluid_pipe.define import FluidPipeNetwork

    class Port(object):
        def __init__(self, pos, face, mode):
            self.x, self.y, self.z = pos
            self.io_mode = mode
            self.access_facing = face
            dx, dy, dz = NEIGHBOR_BLOCKS_ENUM[face]
            self.target_pos = (self.x + dx, self.y + dy, self.z + dz)

        def bound_network(self, network):
            self.network = network

        def get_bounded_network(self):
            return self.network

    class Network(BaseNetwork):
        def get_data_store_node(self):
            return min(self.nodes)

        def save_network_data(self):
            self.saved += 1
            self.store[self.dim, min(self.nodes)] = self.volume

        def load_network_data(self):
            self.volume = self.store.get((self.dim, min(self.nodes)), 0)

    class Pool(LogicModule):
        def __init__(self):
            self._bind_listen_events = []
            self.networks_pool = set()
            self.nodes_pool = {}
            self.access_points_pool = {}
            self.container_nodes_pool = {}
            self.network_cls = Network
            self.parts = []
            self.store = {}
            self.ports = {}
            self._tick_counter = 0
            self.searches = 0

        def invalidate_network_machines(self, network):
            pass

        def bfs_find_connections(self, dim, start, walked=None):
            if start in walked:
                return None
            for part in self.parts:
                if start not in part:
                    continue
                self.searches += 1
                nodes = set(part) - walked
                walked.update(nodes)
                inputs, outputs = set(), set()
                for pos in nodes:
                    face, mode = self.ports.get(pos, (0, AP_MODE_INPUT))
                    port = Port(pos, face, mode)
                    (inputs if mode == AP_MODE_INPUT else outputs).add(port)
                network = Network(dim, inputs, outputs, nodes, "test:pipe")
                network.store, network.saved = self.store, 0
                network.load_network_data()
                return network
            return None

        def build(self, pos, dim=0):
            network = self.get_and_init_network(dim, pos)
            self.apply_network_to_pool(network)
            return network

    pool = Pool()
    nodes = [(i, 1, 0) for i in range(6)]
    pool.parts = [nodes[:2], nodes[2:5], nodes[5:]]
    left, right, separate = [pool.build(nodes[i]) for i in (0, 2, 5)]
    other_dim = pool.build(nodes[0], 1)
    left.volume = 41
    pool.parts = [nodes[:5], nodes[5:]]
    merged = pool.build(nodes[4])
    assert pool.networks_pool == set((merged, separate, other_dim))
    assert merged.volume == 41 and left.saved == right.saved == 1
    assert pool.nodes_pool[1][nodes[0]] is other_dim
    # 旧网络延迟清理不能保存过时数据或删除新接入点。
    pool.networks_pool.add(left)
    left.volume = 7
    pool.delete_network(left)
    assert left.saved == 1 and pool.store[0, nodes[0]] == 41
    for port in merged.group_inputs:
        assert pool.access_points_pool[0, port.x, port.y, port.z, 0] is port
        assert merged in pool.container_nodes_pool[0, port.target_pos].inputs.values()

    merged.volume = 39
    pool.parts = [nodes[:1], nodes[1:3], nodes[3:5], nodes[5:]]
    for _ in range(5):
        pool.build(nodes[1])
    assert len(pool.networks_pool) == 5 and len(pool.access_points_pool) == 8
    assert pool.nodes_pool[0][nodes[0]].volume == 39
    for part in pool.parts:
        assert all(pool.nodes_pool[0][pos].nodes == set(part) for pos in part)

    # 第二个面接管第一个面时，两个方向必须指向最终网络。
    faces = Pool()
    a, b = NEIGHBOR_BLOCKS_ENUM[:2]
    faces.ports = {a: (OPPOSITE_FACING[0], AP_MODE_INPUT), b: (OPPOSITE_FACING[1], AP_MODE_OUTPUT)}
    faces.parts = [(a,)]
    old = faces.build(a)
    faces.parts = [(a, b)]
    container = faces.GetContainerNode(0, 0, 0, 0)
    assert old not in faces.networks_pool and len(faces.networks_pool) == 1
    assert container.inputs[0] is container.outputs[1] is faces.nodes_pool[0][a]
    fresh = faces.GetContainerNode(0, 0, 0, 0, set(), False)
    assert fresh.inputs[0] is fresh.outputs[1] is faces.nodes_pool[0][b]
    assert not faces.SetAccessPointIOMode(next(iter(old.group_inputs)), AP_MODE_OUTPUT)

    # 一批加载事件中的多台机器共享同一个连通分量，只完整遍历一次。
    batch = Pool()
    batch.parts = [nodes]
    batch.transmitter_check_func = lambda name: name == "test:pipe"
    batch.transmittable_block_check_func = lambda name, dim, pos: name == "test:machine"
    batch.discover_energy_faces = lambda *args: False
    batch.refresh_transmitter_connections = lambda *args: None
    batch.refresh_nearby_transmitter_connections = lambda *args: None
    entries = []
    for x, y, z in nodes:
        entries.append(dict(posX=x, posY=y, posZ=z, blockName="test:pipe"))
        entries.append(dict(posX=x, posY=y - 1, posZ=z, blockName="test:machine"))
    for index in (1, 2):
        batch.refresh_loaded_block_entities(0, entries)
        assert len(batch.networks_pool) == 1 and batch.searches == index
        for x, y, z in nodes:
            container = batch.container_nodes_pool[0, (x, y - 1, z)]
            assert container.inputs[1] is batch.nodes_pool[0][x, y, z]

    # 调度前一个网络时删除的其他网络不会在同一轮继续传输。
    called = []

    def visit(current):
        called.append(current)
        for network in list(pool.networks_pool):
            if network is not current:
                pool.delete_network(network)

    pool.on_network_tick = visit
    pool._tick_counter = 4
    pool.onWorldTick(None)
    assert len(called) == len(pool.networks_pool) == 1

    times = set()
    for cls in (WireNetwork, ItemPipeNetwork, FluidPipeNetwork):
        pool.network_cls = cls
        pool._tick_counter = 0
        ticks = []
        pool.on_network_tick = lambda n: ticks.append(pool._tick_counter)
        for _ in range(100):
            pool.onWorldTick(None)
        assert len(ticks) == 20 and all(y - x == 5 for x, y in zip(ticks, ticks[1:]))
        assert times.isdisjoint(ticks)
        times.update(ticks)
    return True
