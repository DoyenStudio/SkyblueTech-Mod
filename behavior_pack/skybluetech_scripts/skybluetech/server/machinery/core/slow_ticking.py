# coding=utf-8
"""累计全局调度机器的有效模拟刻，每五刻统一派发低频回调。"""
import traceback

from mod_log import logger
from mod.server import extraServerApi as serverApi
from skybluetech_scripts.tooldelta.general import ServerInitCallback, ServerUninitCallback
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID
from ....common.events.misc.factory_settings import LowPerformanceModeRequest, LowPerformanceModeState


INTERVAL = 5
MODE_KEY = "skybluetech:low_performance_mode"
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
    LowPerformanceModeState(enabled).sendAll()


@ServerInitCallback()
def load_factory_mode():
    global enabled
    saved = CF.CreateExtraData(LEVEL_ID).GetExtraData(MODE_KEY)
    enabled = True if saved is None else bool(saved)


@LowPerformanceModeRequest.Listen()
def on_factory_mode_request(event):
    player_id = event.player_id
    if player_id not in serverApi.GetPlayerList():
        return
    value = event.enabled
    if type(value) is bool and value != enabled:
        # 权限身份：0 访客，1 成员，2 操作员，3 自定义。
        if player_id != serverApi.GetHostPlayerId() and CF.CreatePlayer(player_id).GetPlayerOperation() != 2:
            CF.CreateMsg(LEVEL_ID).NotifyOneMessage(player_id, "蔚蓝科技： 仅房主或管理员可更改低性能模式")
        elif CF.CreateExtraData(LEVEL_ID).SetExtraData(MODE_KEY, value, True):
            SetLowPerformanceMode(value)
            message = "蔚蓝科技： 工厂低性能模式已开启" if value else "蔚蓝科技： 工厂低性能模式已关闭"
            CF.CreateGame(LEVEL_ID).SetNotifyMsg(message)
            return
        else:
            CF.CreateMsg(LEVEL_ID).NotifyOneMessage(player_id, "蔚蓝科技： 工厂低性能模式设置保存失败")
    LowPerformanceModeState(enabled).send(player_id)


@ServerUninitCallback()
def _clear():
    global enabled, _phase
    _pending.clear()
    _phase = 0
    enabled = True
