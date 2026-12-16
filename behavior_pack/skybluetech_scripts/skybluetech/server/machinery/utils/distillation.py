# coding=utf-8
from skybluetech_scripts.skybluetech.common.define import flags
from skybluetech_scripts.skybluetech.common.mini_jei.machinery.distillation_column import DistillationPlan
from skybluetech_scripts.skybluetech.common.mini_jei.machinery.liquid_air_distillation import (
    LiquidAirDistillationRecipe,
)
from skybluetech_scripts.skybluetech.server.machinery.utils.fluid_batch import (
    advance_fluid_batches, fluid_batch_count, whole_output,
)


def remaining_feed(recipe, volume, plan):
    # 低供热时蒸馏水可能连续扣 0.3 mB，直接相减会令最后 0.1 mB 略低于门槛。
    # 仅在库存和扣量都能按标称比例无损换算时用整数相减，保留旧零头和过热损耗。
    if len(plan.output_volumes) == 1:
        units = int(round(volume * recipe.produce / float(recipe.consume)))
        produced = plan.output_volumes[0]
        if (volume == units * recipe.consume / float(recipe.produce)
                and plan.feed_volume == produced * recipe.consume / float(recipe.produce)):
            return (units - produced) * recipe.consume / float(recipe.produce)
    return volume - plan.feed_volume


def _chamber_batch(recipe, plan, temperature, source_volume, available_heat):
    # 小型蒸馏仓和蒸馏塔的兼容配方共用收率。过热时仍按实际温度多耗原料。
    if temperature > recipe.fit_temperature and recipe.max_temperature > recipe.fit_temperature:
        feed, product = plan.feed_volume, plan.output_volumes[0]
    else:
        feed, product = recipe.consume, recipe.produce
    # 优先让进出料都为整数。尾料或供热不足一组时，仍可按整 mB 产物结算。
    size = recipe.produce // fluid_batch_count((recipe.consume, recipe.produce))
    size = min(size, whole_output(source_volume, feed, product))
    if recipe.heat_per_produce > 0:
        size = min(size, int(available_heat / recipe.heat_per_produce))
    if size < 1:
        return None
    consume = min(source_volume, feed * size / float(product))
    return DistillationPlan(consume, [size], recipe.heat_per_produce * size)


def _fraction_batch(recipe, plan, source_volume, available_heat):
    if isinstance(recipe, LiquidAirDistillationRecipe):
        # 优先整份液空，避免把 25 mB 进料拆出小数。尾料仍可按 78 氮、1 氩、21 氧联产。
        volumes = recipe.output_volumes
        heat = recipe.heat_cost
        if source_volume >= recipe.input_volume and available_heat >= heat:
            return DistillationPlan(recipe.input_volume, volumes, heat)
    else:
        # 普通分馏按当前温度还原一份配方。未汽化的零头留在残液里，只收实际汽化热。
        volumes = [
            whole_output(recipe.input_volume, plan.feed_volume, v)
            for v in plan.output_volumes[:-1]
        ]
        volumes.append(recipe.input_volume - sum(volumes))
        heat = recipe.input_volume * recipe.feed_heat_cost + sum(
            volume * fraction.latent_heat for volume, fraction in zip(volumes, recipe.fractions)
        )
    count = fluid_batch_count(volumes)
    return DistillationPlan(
        recipe.input_volume / float(count), [v // count for v in volumes], heat / count
    )


def advance_distillation(machine, recipe, plan, source, targets, available_heat):
    """先检查整组库存和热量。返回停机原因和本刻要提交的整量计划。"""
    if len(plan.output_volumes) == 1:
        batch = _chamber_batch(recipe, plan, machine.kelvin, source.volume, available_heat)
        if batch is None:
            return flags.DEACTIVE_FLAG_NO_RECIPE, None
        output_ids = (recipe.produce_matter,)
        step = plan.output_volumes[0]
        batch_size = batch.output_volumes[0]
    else:
        batch = _fraction_batch(recipe, plan, source.volume, available_heat)
        output_ids = recipe.output_fluids
        step = plan.feed_volume * recipe.tick_duration / recipe.input_volume
        batch_size = batch.feed_volume * recipe.tick_duration / recipe.input_volume

    limit = source.volume / batch.feed_volume
    if batch.heat_cost > 0:
        limit = min(limit, available_heat / batch.heat_cost)
    if limit < 1:
        return flags.DEACTIVE_FLAG_NO_RECIPE, None
    for target, fluid_id, amount in zip(targets, output_ids, batch.output_volumes):
        if target.isFull() or target.max_volume - target.volume < amount:
            return flags.DEACTIVE_FLAG_FLUID_FULL, None
        if not amount:
            continue
        if target.fluid_id not in (None, fluid_id):
            return flags.DEACTIVE_FLAG_FLUID_NOT_MATCH, None
        limit = min(limit, (target.max_volume - target.volume) / amount)

    key = "st:distill_progress:" + recipe.collection_name
    batches = advance_fluid_batches(machine.bdata, key, step, limit, batch_size)
    if not batches:
        return 0, None
    return 0, DistillationPlan(
        batch.feed_volume * batches,
        [amount * batches for amount in batch.output_volumes],
        batch.heat_cost * batches,
    )
