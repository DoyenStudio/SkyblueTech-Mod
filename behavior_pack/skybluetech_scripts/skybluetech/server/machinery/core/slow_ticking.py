# coding=utf-8
"""累计全局调度机器的有效模拟刻，每五刻统一派发低频回调。"""
import traceback

from mod_log import logger
from skybluetech_scripts.tooldelta.general import ServerUninitCallback


INTERVAL = 5
enabled = True
_pending = {}
_phase = 0


def record(dispatcher):
    elapsed = _pending.get(dispatcher, 0) + 1
    _pending[dispatcher] = elapsed
    if dispatcher.slow_tick_deadline is not None and elapsed >= dispatcher.slow_tick_deadline:
        flush(dispatcher)


def pending_ticks(dispatcher):
    return _pending.get(dispatcher, 0)


def flush(dispatcher):
    elapsed = _pending.pop(dispatcher, 0)
    if elapsed:
        dispatcher.CallOnSlowTickingHandlers(elapsed)


def discard(dispatcher):
    _pending.pop(dispatcher, None)


def on_sim_tick():
    global _phase
    _phase = (_phase + 1) % INTERVAL
    if _phase == 0:
        _flush_all()


def _flush_all():
    for dispatcher in list(_pending):
        flush_safely(dispatcher)


def flush_safely(dispatcher):
    try:
        flush(dispatcher)
    except Exception:
        # 世界和区块事件共用一次派发，某台机器故障不能阻断其他机器。
        logger.error(traceback.format_exc())


def SetLowPerformanceMode(value):
    """切换本次服务端会话的机器调度模式，并结清已有的有效刻。"""
    global enabled
    if enabled == bool(value):
        return
    _flush_all()
    enabled = bool(value)


@ServerUninitCallback()
def _clear():
    global enabled, _phase
    _pending.clear()
    _phase = 0
    enabled = True
