# coding=utf-8
"""Pair-wise optional transactions; native inventories remain host-owned."""
from ... import transferlib

# 空闲网络退避步数（每步 5 模拟刻）：0 -> 5t, 1 -> 10t, 3 -> 20t, 5 -> 30t（1.5s 上限）。
# 容器变化事件或成功搬运会立刻归零唤醒。
_IDLE_BACKOFF = (0, 1, 3, 5)
# 所有非空槽位均可直接抽取的原版容器类型，无需额外 extract 探针。
_DIRECT_EXTRACT_KINDS = frozenset((
    "chest",
    "barrel",
    "shulker",
    "hopper",
    "dispenser",
    "dropper",
))


def _clear_inventory_cache(network, clear_endpoints=False, wake_all=False):
    from .logic import logic_module
    # A provider may persist without a container-change event.
    # Other networks can share its inventory or be changed by its callbacks.
    for current in set(logic_module.networks_pool) | set((network,)):
        current._cache_block_names.clear()
        current._cache_slotposes.clear()
        current._cache_slotitems.clear()
        current._cache_slot_summary.clear()
        current._cache_chest_pairs.clear()
        if clear_endpoints:
            current._cache_endpoints.clear()
        if wake_all:
            current.wake_transfer()
        else:
            current._cache_version += 1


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


def _is_blocked_ap(network, blocked, get_block_name, ap):
    if not blocked:
        return False
    machine = transferlib.GetLoadedMachine(ap.dim, *ap.target_pos)
    if machine is not None:
        return machine.block_name in blocked
    return get_block_name(network, ap.target_pos) in blocked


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


def _get_endpoint(network, api, ap):
    cache = network._cache_endpoints
    cached = cache.get(ap)
    if cached is not None:
        cached_api, endpoint, port = cached
        if cached_api is api and endpoint.valid():
            if port is None or port.valid():
                return endpoint
        cache.pop(ap, None)
    endpoint = transferlib.at_access(api.ITEM, ap)
    if endpoint is not None:
        cache[ap] = (api, endpoint, _machine_port(ap, endpoint))
    return endpoint


def _is_direct_extract_source(source, source_port):
    if source_port is not None:
        return True
    handler = getattr(source, "handler", source)
    return getattr(handler, "kind", None) in _DIRECT_EXTRACT_KINDS


def _filter_extractable(api, source, resources, tx):
    extractable = []
    for resource in resources:
        with api.open_transaction(tx) as probe:
            if source.extract(resource, 1, probe) > 0:
                extractable.append(resource)
    return tuple(extractable)


def _move(api, source, target, budget, input_ap, read_slots, source_port=None,
          cached_resources=None, rejected=None, full_inputs=None):
    moved = 0
    source_ids = source.storage_ids
    if not source_ids or not target.storage_ids:
        return 0, not source_ids, cached_resources
    source_slot_count = len(source_port.outputs) if source_port is not None else len(source_ids)
    if source_slot_count <= 0:
        return 0, True, ()
    if (cached_resources is not None and rejected
            and all((input_ap, resource) in rejected for resource in cached_resources)):
        return 0, False, cached_resources
    with api.open_transaction() as tx:
        # A full machine input cannot accept anything from a large chest.
        # Read the real slots via the same transaction, never a tick cache.
        port = _machine_port(input_ap, target)
        if port is not None:
            if not port.inputs:
                if full_inputs is not None:
                    full_inputs.add(input_ap)
                return 0, False, cached_resources
            if len(port.inputs) < source_slot_count:
                if all(target.get_amount(i, tx) >= target.get_capacity(i) for i in port.inputs):
                    if full_inputs is not None:
                        full_inputs.add(input_ap)
                    return 0, False, cached_resources
        # Bulk extraction preserves custom endpoint rules. Repeated identities
        # need only one attempt, even when they occupy several sparse slots.
        if cached_resources is not None:
            resources = cached_resources
        elif source_port is not None:
            resources = []
            seen = set()
            for slot in source_port.outputs:
                resource = source.get_resource(slot, tx)
                if resource is None or resource in seen:
                    continue
                seen.add(resource)
                resources.append(resource)
            if not resources:
                return 0, True, ()
            resources = tuple(resources)
        elif read_slots is not None:
            entries = read_slots(source, tx)
            if not entries:
                return 0, True, ()
            resources = []
            seen = set()
            for _, resource, _ in entries:
                if resource not in seen:
                    seen.add(resource)
                    resources.append(resource)
            if not _is_direct_extract_source(source, source_port):
                resources = _filter_extractable(api, source, resources, tx)
                if not resources:
                    return 0, True, ()
            else:
                resources = tuple(resources)
        else:
            slots = source.get_slots()
            if not slots:
                return 0, True, ()
            resources = []
            seen = set()
            for slot in slots:
                resource = source.get_resource(slot, tx)
                if resource is None or resource in seen:
                    continue
                seen.add(resource)
                resources.append(resource)
            if not resources:
                return 0, True, ()
            if not _is_direct_extract_source(source, source_port):
                resources = _filter_extractable(api, source, resources, tx)
                if not resources:
                    return 0, True, ()
            else:
                resources = tuple(resources)
        for resource in resources:
            if rejected is not None and (input_ap, resource) in rejected:
                continue
            if port is not None and not any(target.is_valid(i, resource) for i in port.inputs):
                if rejected is not None:
                    rejected.add((input_ap, resource))
                continue
            delta = api.move_item(source, target, resource, budget - moved, tx)
            if delta > 0:
                moved += delta
                if moved == budget:
                    break
            elif rejected is not None:
                rejected.add((input_ap, resource))
        # No movement means no writes. Abort the probe instead of verifying
        # every slot in a read-only source inventory twice at root commit.
        if moved:
            tx.commit()
    return moved, False, (None if moved else resources)


def _clear_rejected_for_source(rejected, full_inputs, output_pos, pair_pos):
    if full_inputs:
        for ap in list(full_inputs):
            if ap.target_pos == output_pos or ap.target_pos == pair_pos:
                full_inputs.discard(ap)
    if rejected:
        for entry in list(rejected):
            pos = entry[0].target_pos
            if pos == output_pos or pos == pair_pos:
                rejected.discard(entry)


def _flush_legacy_inputs(network, legacy_inputs, output_ap, budget, legacy_tick):
    if not legacy_inputs or budget <= 0:
        return 0
    batch = tuple(legacy_inputs)
    del legacy_inputs[:]
    return legacy_tick(network, batch, (output_ap,), budget)


def tick(network):
    if network._poll_countdown > 0:
        network._poll_countdown -= 1
        return

    from .logic import (
        InvalidateContainerCaches,
        _get_block_name,
        _get_chest_pair,
        _get_container_slotposes,
        _legacy_network_tick,
        logic_module,
    )
    api = transferlib.api
    budget = network.transfer_speed
    initial_budget = budget
    # Disconnected branches retain their ports for a later reconnection.
    # No container, machine or blacklist lookup is needed on a one-sided pipe.
    raw_inputs = network.get_input_access_points()
    if budget <= 0 or not raw_inputs:
        return
    raw_outputs = network.get_output_access_points()
    if not raw_outputs:
        return
    blocked = logic_module.blocked_block_names
    if blocked:
        inputs = tuple(
            ap for ap in raw_inputs
            if not _is_blocked_ap(network, blocked, _get_block_name, ap)
        )
        if not inputs:
            return
        outputs = tuple(
            ap for ap in raw_outputs
            if not _is_blocked_ap(network, blocked, _get_block_name, ap)
        )
        if not outputs:
            return
    else:
        inputs = raw_inputs
        outputs = raw_outputs

    start = network._output_cursor % len(outputs)
    network._output_cursor = (start + 1) % len(outputs)
    outputs = _unique_chests(network, outputs[start:] + outputs[:start])
    inputs = _unique_chests(network, inputs)
    read_slots = getattr(api, "read_item_slots", None)
    had_error = False
    rejected = set()
    full_inputs = set()

    for output_ap in outputs:
        pair_pos = _get_chest_pair(network, output_ap.target_pos)
        source = None
        source_port = None
        source_queried = False
        source_legacy_size = None
        cached_resources = None
        legacy_inputs = []
        for input_ap in inputs:
            if input_ap.target_pos in (output_ap.target_pos, pair_pos):
                continue
            if input_ap in full_inputs:
                continue
            try:
                if not source_queried:
                    source = _get_endpoint(network, api, output_ap)
                    source_port = _machine_port(output_ap, source) if source is not None else None
                    source_queried = True
                if source is not None:
                    if not source.storage_ids:
                        break
                    if source_port is not None and not source_port.outputs:
                        break
                # Exceptions are not evidence of an unsupported port and
                # never cause fallback.
                target = _get_endpoint(network, api, input_ap) if source is not None else None
                if source is not None and target is not None:
                    if legacy_inputs:
                        cached_resources = None
                        moved = _flush_legacy_inputs(
                            network, legacy_inputs, output_ap, budget, _legacy_network_tick
                        )
                        if moved:
                            _clear_rejected_for_source(
                                rejected, full_inputs, output_ap.target_pos, pair_pos
                            )
                            budget -= moved
                            if budget <= 0:
                                network.wake_transfer()
                                return
                    if not target.storage_ids:
                        full_inputs.add(input_ap)
                        continue
                    moved, source_empty, cached_resources = _move(
                        api, source, target, budget, input_ap, read_slots,
                        source_port, cached_resources, rejected, full_inputs
                    )
                    if source_empty:
                        break
                    if moved:
                        _clear_inventory_cache(network)
                        InvalidateContainerCaches(network.dim, output_ap.target_pos)
                        InvalidateContainerCaches(network.dim, input_ap.target_pos)
                        _clear_rejected_for_source(
                            rejected, full_inputs, output_ap.target_pos, pair_pos
                        )
                    budget -= moved
                else:
                    if source_legacy_size is None:
                        source_legacy_size = len(
                            _get_container_slotposes(network, output_ap.target_pos)[0]
                        )
                    if source_legacy_size <= 0:
                        break
                    if not _get_container_slotposes(network, input_ap.target_pos)[0]:
                        continue
                    legacy_inputs.append(input_ap)
                    continue
            except api.TransactionError:
                had_error = True
                _clear_inventory_cache(network, clear_endpoints=True, wake_all=True)
                rejected.clear()
                full_inputs.clear()
                del legacy_inputs[:]
                source_queried = False
                source_port = None
                source_legacy_size = None
                cached_resources = None
                continue
            except Exception:
                _clear_inventory_cache(network, clear_endpoints=True, wake_all=True)
                raise
            if budget <= 0:
                network.wake_transfer()
                return

        if legacy_inputs and budget > 0:
            moved = _flush_legacy_inputs(
                network, legacy_inputs, output_ap, budget, _legacy_network_tick
            )
            if moved:
                _clear_rejected_for_source(
                    rejected, full_inputs, output_ap.target_pos, pair_pos
                )
                budget -= moved
                if budget <= 0:
                    network.wake_transfer()
                    return

    if budget < initial_budget or had_error:
        network.wake_transfer()
    else:
        steps = network._idle_steps
        if steps < len(_IDLE_BACKOFF) - 1:
            network._idle_steps = steps + 1
        network._poll_countdown = _IDLE_BACKOFF[network._idle_steps]
