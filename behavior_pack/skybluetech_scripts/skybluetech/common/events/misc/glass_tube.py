# coding=utf-8
from skybluetech_scripts.tooldelta.events.basic import CustomS2CEvent


class GlassTubeInteractFeedbackEvent(CustomS2CEvent):
    name = "st:GlassTubeInteractFeedback"

    def __init__(
        self,
        dim=0,
        x=0.0,
        y=0.0,
        z=0.0,
        sound_name="",
        volume=1.0,
        pitch=1.0,
        actor_id="",
        tip_message="",
    ):
        # type: (int, float, float, float, str, float, float, str, str) -> None
        self.dim = dim
        self.x = x
        self.y = y
        self.z = z
        self.sound_name = sound_name
        self.volume = volume
        self.pitch = pitch
        self.actor_id = actor_id
        self.tip_message = tip_message

    def marshal(self):
        return {
            "dim": self.dim,
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "sound_name": self.sound_name,
            "volume": self.volume,
            "pitch": self.pitch,
            "actor_id": self.actor_id,
            "tip_message": self.tip_message,
        }

    @classmethod
    def unmarshal(cls, data):
        return cls(
            dim=data["dim"],
            x=data["x"],
            y=data["y"],
            z=data["z"],
            sound_name=data["sound_name"],
            volume=data["volume"],
            pitch=data["pitch"],
            actor_id=data.get("actor_id", ""),
            tip_message=data.get("tip_message", ""),
        )
