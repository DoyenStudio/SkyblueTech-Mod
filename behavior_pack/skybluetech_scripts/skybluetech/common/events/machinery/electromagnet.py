# coding=utf-8
from skybluetech_scripts.tooldelta.events import CustomC2SEvent, CustomS2CEvent


class MagnetStructureSync(CustomS2CEvent):
    name = "st:MagnetStructureSync"

    def __init__(
        self,
        entity_id,
        lifecycle_id,
        dim,
        spawn_pos,
        slide_dir,
        bbox_offset,
        offset,
        velocity,
        palette_data,
        start_offset=0.0,
        physx_probe=None,
    ):
        self.entity_id = entity_id
        self.lifecycle_id = lifecycle_id
        self.dim = dim
        self.spawn_pos = tuple(spawn_pos)
        self.slide_dir = tuple(slide_dir)
        self.bbox_offset = tuple(bbox_offset)
        self.offset = float(offset)
        self.velocity = float(velocity)
        self.palette_data = palette_data
        self.start_offset = float(start_offset)
        self.physx_probe = tuple(physx_probe) if physx_probe else None

    def marshal(self):
        return {
            "entity_id": self.entity_id,
            "lifecycle_id": self.lifecycle_id,
            "dim": self.dim,
            "spawn_pos": list(self.spawn_pos),
            "slide_dir": list(self.slide_dir),
            "bbox_offset": list(self.bbox_offset),
            "offset": self.offset,
            "velocity": self.velocity,
            "palette_data": self.palette_data,
            "start_offset": self.start_offset,
            "physx_probe": list(self.physx_probe) if self.physx_probe else None,
        }

    @classmethod
    def unmarshal(cls, data):
        return cls(
            data["entity_id"],
            data["lifecycle_id"],
            data["dim"],
            data["spawn_pos"],
            data["slide_dir"],
            data["bbox_offset"],
            data["offset"],
            data["velocity"],
            data["palette_data"],
            data.get("start_offset", 0.0),
            data.get("physx_probe"),
        )


class MagnetStructurePose(CustomS2CEvent):
    name = "st:MagnetStructurePose"

    def __init__(self, entity_id, lifecycle_id, offset, velocity):
        self.entity_id = entity_id
        self.lifecycle_id = lifecycle_id
        self.offset = float(offset)
        self.velocity = float(velocity)

    def marshal(self):
        return {
            "entity_id": self.entity_id,
            "lifecycle_id": self.lifecycle_id,
            "offset": self.offset,
            "velocity": self.velocity,
        }

    @classmethod
    def unmarshal(cls, data):
        return cls(
            data["entity_id"],
            data["lifecycle_id"],
            data["offset"],
            data["velocity"],
        )


class MagnetStructureDestroy(CustomS2CEvent):
    name = "st:MagnetStructureDestroy"

    def __init__(self, entity_id, lifecycle_id=""):
        self.entity_id = entity_id
        self.lifecycle_id = lifecycle_id

    def marshal(self):
        return {
            "entity_id": self.entity_id,
            "lifecycle_id": self.lifecycle_id,
        }

    @classmethod
    def unmarshal(cls, data):
        return cls(data["entity_id"], data.get("lifecycle_id", ""))


class MagnetStructureRequestSync(CustomC2SEvent):
    name = "st:MagnetStructureRequestSync"

    def __init__(self, player_id=""):
        self.player_id = player_id

    def marshal(self):
        return {}

    @classmethod
    def unmarshal(cls, data):
        return cls(data.get("__id__", ""))


class MagnetRiderCarry(CustomC2SEvent):
    name = "st:MagnetRiderCarry"

    def __init__(
        self,
        entity_id="",
        vx=0.0,
        vy=0.0,
        vz=0.0,
        dx=0.0,
        dz=0.0,
        airborne=False,
        glued=False,
        player_id="",
    ):
        self.entity_id = entity_id
        self.vx = float(vx)
        self.vy = float(vy)
        self.vz = float(vz)
        self.dx = float(dx)
        self.dz = float(dz)
        self.airborne = bool(airborne)
        self.glued = bool(glued)
        self.player_id = player_id

    def marshal(self):
        return {
            "entity_id": self.entity_id,
            "vx": self.vx,
            "vy": self.vy,
            "vz": self.vz,
            "dx": self.dx,
            "dz": self.dz,
            "airborne": self.airborne,
            "glued": self.glued,
        }

    @classmethod
    def unmarshal(cls, data):
        return cls(
            data.get("entity_id", ""),
            data.get("vx", 0.0),
            data.get("vy", 0.0),
            data.get("vz", 0.0),
            data.get("dx", 0.0),
            data.get("dz", 0.0),
            data.get("airborne", False),
            data.get("glued", False),
            data.get("__id__", ""),
        )
