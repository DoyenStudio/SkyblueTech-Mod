# coding=utf-8
"""Run in the game's MCDK server console only. These cases never touch world blocks."""


def check_pipe_skips_unconnected_branches():
    from skybluetech_scripts.skybluetech.server.transmitters.item_pipe import transfer
    from skybluetech_scripts.skybluetech.server.transmitters.item_pipe import logic

    class Branch(object):
        transfer_speed = 5
        _output_cursor = 2

        def __init__(self, inputs, outputs):
            self.inputs, self.outputs = inputs, outputs

        def get_input_access_points(self):
            return self.inputs

        def get_output_access_points(self):
            return self.outputs

    class Access(object):
        dim = 0
        target_pos = (0, 0, 0)

    reads = []
    blocked = logic.logic_module.is_blocked_target
    before = vars(logic.logic_module).get("is_blocked_target")
    try:
        logic.logic_module.is_blocked_target = lambda dim, pos: reads.append(pos) or False
        for ins, outs in (((Access(),), ()), ((), (Access(),))):
            branch = Branch(ins, outs)
            transfer.tick(branch)
            assert logic._legacy_network_tick(branch) == 0
            assert branch._output_cursor == 2
        branch = Branch((Access(),), (Access(),))
        branch.transfer_speed = 0
        transfer.tick(branch)
        assert logic._legacy_network_tick(branch) == 0 and branch._output_cursor == 2
    finally:
        if before is None:
            del logic.logic_module.is_blocked_target
        else:
            logic.logic_module.is_blocked_target = before
    assert not reads, reads
    assert logic.logic_module.is_blocked_target == blocked


def check_wire_reuse():
    from skybluetech_scripts.skybluetech.server.transmitters.wire import logic
    from skybluetech_scripts.skybluetech.server import transferlib as tl
    from skybluetech_scripts.skybluetech.server.machinery.basic.base_machine import BaseMachine

    class Stub(object):
        pass

    class Endpoint(object):
        stale = False
        checks = 0

        def __init__(self, machine):
            self.handler = machine._radium_energy_views[1][(face, 0)]
            self.storage_ids = frozenset((machine._radium_rf,))

        def check(self):
            self.checks += 1
            if self.stale:
                raise tl.api.TransactionError("stale")

    class Machine(BaseMachine):
        store_rf = 40
        store_rf_max = 40

        def __init__(self):
            pass

    def machine():
        m = Machine()
        m.store_rf_max, m.store_rf = 40, 40
        m.energy_io_mode = {face: 0}
        m._radium_rf = object()
        m._radium_energy_views = (m._radium_rf, {(face, 0): object()})
        return m

    ap = Stub()
    ap.target_pos, ap.dim, ap.access_facing = (1, 2, 3), 0, 2
    face = tl.OPPOSITE_FACING[ap.access_facing]
    current = [machine()]
    queries = []

    def resolve(cap, access):
        queries.append(access)
        return Endpoint(current[0])

    old_load, old_access = tl.GetLoadedMachine, tl.at_access
    try:
        tl.GetLoadedMachine = lambda *args: current[0]
        tl.at_access = resolve
        cache = {}
        target = tl.wire_input(ap, cache)
        alias = Stub()
        alias.storage_ids = set(target.storage_ids) | set((object(),))
        group = [(True, target, ap), (True, alias, ap)]
        assert logic._transactional_targets(group, cache) == []
        assert tl.wire_input(ap, cache) is target and target.checks == 1 and len(queries) == 1
        current[0].store_rf = 12
        assert logic._transactional_targets(group[:1], cache) == [target]
        target.stale = True
        new_target = tl.wire_input(ap, cache)
        assert new_target is not target and len(queries) == 2
        logic._transactional_targets([(True, new_target, ap)], cache)
        current[0].energy_io_mode[face] = 1
        assert tl.wire_input(ap, cache) is not new_target
        current[0].energy_io_mode[face] = 0
        logic._transactional_targets([(True, new_target, ap)], cache)
        current[0]._radium_energy_views[1][(face, 0)] = object()
        changed_view = tl.wire_input(ap, cache)
        assert changed_view is not new_target
        logic._transactional_targets([(True, changed_view, ap)], cache)
        current[0] = machine()
        assert tl.wire_input(ap, cache) is not changed_view
        alias.storage_ids = frozenset((object(),))
        assert logic._transactional_targets([(True, alias, ap)], cache) == [alias]
        assert tl.wire_input(ap, cache) is not alias
    finally:
        tl.GetLoadedMachine, tl.at_access = old_load, old_access


def check_wire_budget_and_order():
    from skybluetech_scripts.skybluetech.server import transferlib as tl
    from skybluetech_scripts.skybluetech.server.transmitters.wire import logic

    class Access(object):
        dim, access_facing = 0, 2

        def __init__(self, x, capacity, amount):
            self.target_pos = (x, 0, 0)
            self.store = tl.api.create_energy_storage(capacity, amount)

    class Network(object):
        transfer_speed = 23
        run_ticks, power_through_sum = 0, 0

        def get_input_access_points(self):
            return (first, first, second)

        def get_output_access_points(self):
            return (left, right)

        def trigger_shock(self, moved):
            shocks.append(moved)

    left, right = Access(1, 40, 5), Access(2, 40, 25)
    first, second = Access(3, 10, 0), Access(4, 40, 0)
    net, shocks = Network(), []
    old_load, old_access = tl.GetLoadedMachine, tl.at_access
    old_native = logic.energy._get_energy_handler_unchecked
    try:
        tl.GetLoadedMachine = lambda *args: None
        tl.at_access = lambda cap, ap: ap.store
        logic.energy._get_energy_handler_unchecked = lambda *args: None
        for step in range(4):
            logic.onNetworkTick(net)
            amounts = tuple(ap.store.get_amount() for ap in (left, right, first, second))
            assert amounts == ((0, 7, 10, 13) if step == 0 else (0, 0, 10, 20)), amounts
        assert shocks == [23, 7, 0, 0], shocks
        assert net.power_through_avg == 30 and net.power_through_sum == 0
    finally:
        tl.GetLoadedMachine, tl.at_access = old_load, old_access
        logic.energy._get_energy_handler_unchecked = old_native


def run():
    """Use isolated handlers. Restore all temporary substitutions after each case."""
    check_pipe_skips_unconnected_branches()
    check_wire_reuse()
    check_wire_budget_and_order()
    return True


_result = run()
