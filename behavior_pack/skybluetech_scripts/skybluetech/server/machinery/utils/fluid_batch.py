# coding=utf-8


def fluid_batch_count(volumes):
    """用各路定额的最大公约数，将一份配方拆为比例不变的最小整量批次。"""
    count = 0
    for volume in volumes:
        while volume:
            count, volume = volume, count % volume
    return count


def split_progress(total):
    # 补偿多刻进度累加的浮点误差，不用这个容差扩大槽位容量或热量预算。
    whole = int(total + 1e-9)
    return whole, max(0.0, total - whole)


def whole_output(available, consume, produce):
    # 先乘后除，避免 0.3 / 0.1 截断成 2。未达到 1 mB 时不向上取整。
    volume = available * produce / float(consume)
    return int(volume + 1e-12) if volume >= 1.0 else 0


def advance_fluid_batches(bdata, key, step, limit, batch_size=1.0):
    """step 与 batch_size 同单位，limit 为库存和热量允许完成的批数。

    只保存未完成的进度，不为缺料或堵口预存产能。
    """
    if step <= 0.0 or limit < 1:
        return 0
    progress = bdata[key] or 0.0
    batches, fraction = split_progress((progress + step) / batch_size)
    remaining = fraction * batch_size if batches <= limit else 0.0
    if remaining != progress:
        bdata[key] = remaining
    return min(batches, int(limit))
