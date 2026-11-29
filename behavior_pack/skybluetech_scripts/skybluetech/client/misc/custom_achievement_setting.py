# coding=utf-8
import mod.client.extraClientApi as clientApi
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.extensions.mod_settings import RegisterSetting
from skybluetech_scripts.tooldelta.events.client import (
    UiInitFinishedEvent,
    OnScriptTickClient,
)
from ...common.events.misc.factory_settings import (
    LowPerformanceModeRequest,
    LowPerformanceModeState,
)


SETTING_KEY = "skybluetech_show_achievement_button"
FACTORY_MODE_KEY = "skybluetech_low_performance_mode"
_setting = None
_visible = True
_pending = False


def SetCustomAchievementHudButtonVisible(visible):
    # type: (bool) -> bool
    achievementSys = clientApi.GetSystem("Minecraft", "achievement")
    if not achievementSys:
        return False

    gate = getattr(achievementSys, "mAchievementGate", None)
    if not gate:
        return False

    gate.SetVisible(gate.mGoodBtn, bool(visible), True)
    gate.UpdateScreen(True)
    return True


def onSettingChanged(key, value):
    # type: (str, bool) -> None
    global _visible, _pending
    _visible = bool(value)
    CF.CreateConfigClient(LEVEL_ID).SetConfigData(
        SETTING_KEY, {"visible": _visible}, False
    )
    _pending = not SetCustomAchievementHudButtonVisible(_visible)


@UiInitFinishedEvent.Listen()
def onUiInitFinished(_):
    global _visible, _pending, _setting
    config = CF.CreateConfigClient(LEVEL_ID).GetConfigData(SETTING_KEY, False) or {}
    _visible = config.get("visible", True)
    _setting = RegisterSetting("skybluetech", "蔚蓝科技")
    if _setting is not None:
        _setting.AddText("title", "蔚蓝科技 - 客户端设置")
        _setting.AddToggle(
            SETTING_KEY,
            "是否显示主屏幕成就按钮（可能影响其他模组成就）",
            onSettingChanged,
            default=_visible,
        )
        _setting.AddText("factory_title", "蔚蓝科技 - 工厂设置")
        _setting.AddToggle(
            FACTORY_MODE_KEY,
            "低性能模式（仅房主或管理员可开启）",
            on_factory_mode_changed,
            default=True,
        )
        _setting.AddText(
            "factory_mode_hint",
            "低性能模式下，机器将会以更低的速度合批运行，对大型产线/低性能设备更友好",
        )
        _setting.AddText(
            "factory_mode_hint2",
            "但相应地，该模式可能会导致机器界面动画流畅度下降",
        )
        LowPerformanceModeRequest().send()
    _pending = not SetCustomAchievementHudButtonVisible(_visible)


def on_factory_mode_changed(key, value):
    LowPerformanceModeRequest(value).send()


@LowPerformanceModeState.Listen()
def on_factory_mode_state(event):
    if _setting is not None:
        _setting.SetToggleValue(FACTORY_MODE_KEY, event.enabled)


@OnScriptTickClient.Listen()
def onClientTick(_):
    global _pending
    # 成就界面可能晚于模组 UI 初始化，准备好后仅应用一次。
    if _pending:
        _pending = not SetCustomAchievementHudButtonVisible(_visible)
