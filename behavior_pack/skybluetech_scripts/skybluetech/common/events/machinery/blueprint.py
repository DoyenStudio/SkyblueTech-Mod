# coding=utf-8
from .basic import MachineryOperationC2S
from skybluetech_scripts.tooldelta.events import CustomC2SEvent, CustomS2CEvent


class BlueprintAction(MachineryOperationC2S):
    name = "st:BlueprintAction"
    extra_attrs = ("action", "value")

    def __init__(self, x, y, z, action, value=None, player_id=""):
        super(BlueprintAction, self).__init__(x, y, z, player_id)
        self.action = action
        self.value = value


class BlueprintUpdate(CustomS2CEvent):
    name = "st:BlueprintUpdate"

    def __init__(self, location, action, value):
        self.location = tuple(location)
        self.action = action
        self.value = value

    def marshal(self):
        return {"location": self.location, "action": self.action, "value": self.value}

    @classmethod
    def unmarshal(cls, data):
        return cls(data["location"], data["action"], data["value"])


class BlueprintLibraryReq(CustomC2SEvent):
    name = "st:BlueprintLibReq"

    def __init__(self, action, payload=None, player_id=""):
        self.action = action
        self.payload = payload
        self.player_id = player_id

    def marshal(self):
        return {"action": self.action, "payload": self.payload}

    @classmethod
    def unmarshal(cls, data):
        return cls(data["action"], data.get("payload"), data.get("__id__", ""))


class BlueprintLibraryResp(CustomS2CEvent):
    name = "st:BlueprintLibResp"

    def __init__(self, action, payload=None):
        self.action = action
        self.payload = payload

    def marshal(self):
        return {"action": self.action, "payload": self.payload}

    @classmethod
    def unmarshal(cls, data):
        return cls(data["action"], data.get("payload"))
