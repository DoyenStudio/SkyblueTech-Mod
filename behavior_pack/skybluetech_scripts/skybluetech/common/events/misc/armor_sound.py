# coding=utf-8
from skybluetech_scripts.tooldelta.events.basic import CustomS2CEvent


class SuppressArmorEquipSoundEvent(CustomS2CEvent):
    name = "st:SuppressArmorEquipSound"

    def __init__(self, count=1):
        # type: (int) -> None
        self.count = count

    def marshal(self):
        return {
            "count": self.count,
        }

    @classmethod
    def unmarshal(cls, data):
        return cls(
            count=data.get("count", 1),
        )
