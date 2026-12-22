# coding=utf-8
"""Pair-wise optional transactions; native inventories remain host-owned."""
from skybluetech_scripts.tooldelta.srv import GetItemComp

from ... import transferlib


def _clear_inventory_cache(network):
    from .logic import logic_module
    # A provider may persist without a container-change event.
    # Other networks can share its inventory or be changed by its callbacks.
    for current in set(logic_module.networks_pool) | set((network,)):
        current._cache_block_names.clear()
        current._cache_slotposes.clear()
        current._cache_slotitems.clear()
        current._cache_chest_pairs.clear()


def _unique_chests(network, access_points):
    from .logic import _get_chest_pair
    seen = set()
    result = []
    for ap in access_points:
        pos = ap.target_pos
        pair = _get_chest_pair(network, pos)
        if pair is not None:
            key = (min(pos, pair), max(pos, pair))
            if key in seen:
                continue
            seen.add(key)
        result.append(ap)
    return result


def _machine_port(access, endpoint):
    # Only use our own port's directional slots. An external provider at
    # the same position can expose completely different storage.
    machine = transferlib.GetLoadedMachine(access.dim, *access.target_pos)
    inventory = getattr(machine, "_radium_items", None)
    if inventory is not None:
        port = inventory.ports.get(transferlib.OPPOSITE_FACING[access.access_facing])
        if port is not None and port.storage_ids is endpoint.storage_ids:
            return port
    return None


def _move(api, source, target, budget, input_ap):
    moved = 0
    with api.open_transaction() as tx:
        slots = source.get_slots()
        # A full machine input cannot accept anything from a large chest.
        # Read the real slots via the same transaction, never a tick cache.
        port = _machine_port(input_ap, target)
        if port is not None and len(port.inputs) < len(slots):
            if all(target.get_amount(i, tx) >= target.get_capacity(i) for i in port.inputs):
                return 0
        # Bulk extraction preserves custom endpoint rules. Repeated identities
        # need only one attempt, even when they occupy several sparse slots.
        resources = set()
        for slot in slots:
            resource = source.get_resource(slot, tx)
            if resource is None or resource in resources:
                continue
            resources.add(resource)
            moved += api.move_item(source, target, resource, budget - moved, tx)
            if moved == budget:
                break
        # No movement means no writes. Abort the probe instead of verifying
        # every slot in a read-only source inventory twice at root commit.
        if moved:
            tx.commit()
    return moved


def tick(network):
    from .logic import _get_chest_pair, _legacy_network_tick, logic_module
    api = transferlib.api
    budget = network.transfer_speed
    # Disconnected branches retain their ports for a later reconnection.
    # No container, machine or blacklist lookup is needed on a one-sided pipe.
    raw_inputs = network.get_input_access_points()
    if budget <= 0 or not raw_inputs:
        return
    raw_outputs = network.get_output_access_points()
    if not raw_outputs:
        return
    inputs = tuple(
        ap for ap in raw_inputs
        if not logic_module.is_blocked_target(ap.dim, ap.target_pos)
    )
    if not inputs:
        return
    outputs = tuple(
        ap for ap in raw_outputs
        if not logic_module.is_blocked_target(ap.dim, ap.target_pos)
    )
    if not outputs:
        return

    start = network._output_cursor % len(outputs)
    network._output_cursor = (start + 1) % len(outputs)
    outputs = _unique_chests(network, outputs[start:] + outputs[:start])
    inputs = _unique_chests(network, inputs)
    native_items = GetItemComp()
    for output_ap in outputs:
        pair_pos = _get_chest_pair(network, output_ap.target_pos)
        check_empty = True
        for input_ap in inputs:
            if input_ap.target_pos in (output_ap.target_pos, pair_pos):
                continue
            try:
                # An empty machine output cannot feed any target. The legacy
                # path uses the same machine output slots and face filters.
                source = transferlib.at_access(api.ITEM, output_ap)
                if check_empty and source is not None:
                    port = _machine_port(output_ap, source)
                    if port is not None and not any(source.get_resource(i) is not None
                                                    for i in port.outputs):
                        break
                # Exceptions are not evidence of an unsupported port and
                # never cause fallback.
                target = transferlib.at_access(api.ITEM, input_ap)
                if source is not None and target is not None:
                    moved = _move(api, source, target, budget, input_ap)
                    # A rejected transfer leaves the source alone. The next
                    # pair will still read live slots inside its transaction.
                    check_empty = bool(moved)
                    if moved:
                        _clear_inventory_cache(network)
                else:
                    check_empty = True
                    source_size = native_items.GetContainerSize(output_ap.target_pos, network.dim)
                    target_size = native_items.GetContainerSize(input_ap.target_pos, network.dim)
                    if not source_size or source_size <= 0 or not target_size or target_size <= 0:
                        continue
                    # This call writes all its pending native changes before
                    # returning; no old snapshot survives across a transaction.
                    moved = _legacy_network_tick(
                        network, (input_ap,), (output_ap,), budget)
                budget -= moved
            except api.TransactionError:
                _clear_inventory_cache(network)
                check_empty = True
                continue
            except Exception:
                _clear_inventory_cache(network)
                raise
            if budget <= 0:
                return
