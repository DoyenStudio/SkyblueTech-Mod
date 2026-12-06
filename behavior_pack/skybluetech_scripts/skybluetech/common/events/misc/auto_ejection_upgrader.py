# coding=utf-8
from skybluetech_scripts.tooldelta.events.basic import CustomC2SEvent


class AutoEjectionUpgraderSettingsUpload(CustomC2SEvent):
    name = "st:AEUSU"

    def __init__(self, mask, player_id=""):
        # type: (int, str) -> None
        self.mask = mask
        self.player_id = player_id

    def marshal(self):
        return {"m": self.mask}

    @classmethod
    def unmarshal(cls, data):
        if not isinstance(data, dict):
            return cls(mask=-1, player_id="")
        return cls(
            mask=data.get("m", -1),
            player_id=data.get("__id__", ""),
        )
