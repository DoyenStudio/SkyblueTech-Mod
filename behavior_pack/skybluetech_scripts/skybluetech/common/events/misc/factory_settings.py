# coding=utf-8
from skybluetech_scripts.tooldelta.events.basic import CustomC2SEvent, CustomS2CEvent


class LowPerformanceModeRequest(CustomC2SEvent):
    name = "st:LowPerformanceModeRequest"

    def __init__(self, enabled=None, player_id=""):
        self.enabled = enabled
        self.player_id = player_id

    def marshal(self):
        # 没有 enabled 字段时仅读取当前存档的设置。
        return {} if self.enabled is None else {"enabled": self.enabled}

    @classmethod
    def unmarshal(cls, data):
        return cls(data.get("enabled"), data["__id__"])


class LowPerformanceModeState(CustomS2CEvent):
    name = "st:LowPerformanceModeState"

    def __init__(self, enabled):
        self.enabled = enabled

    def marshal(self):
        return {"enabled": self.enabled}

    @classmethod
    def unmarshal(cls, data):
        return cls(data["enabled"])
