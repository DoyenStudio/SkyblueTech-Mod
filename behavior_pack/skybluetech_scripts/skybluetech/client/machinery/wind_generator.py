# coding=utf-8
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID
from skybluetech_scripts.tooldelta.internal import GetClient
from skybluetech_scripts.tooldelta.events.client import (
    ClientBlockUseEvent,
    ModBlockEntityLoadedClientEvent,
    ModBlockEntityRemoveClientEvent,
)
from skybluetech_scripts.tooldelta.extensions.mod_block_event import (
    asModBlockLoadedListener,
    asModBlockRemovedListener,
)

from ...common.define.id_enum import Machinery
from ...common.events.machinery.wind_generator import (
    WindGeneratorStatesRequest,
    WindGeneratorStatesUpdate,
)
from ...common.utils.block_sync import BlockSync
from ..utils.client_molangs import (
    ANIM_SPEED,
    FACE,
    IS_BASE_BLOCK,
    WIRE_CONNECT_EAST,
    WIRE_CONNECT_NORTH,
    WIRE_CONNECT_SOUTH,
    WIRE_CONNECT_WEST,
)

PaddleEnum = WindGeneratorStatesUpdate

block_sync = BlockSync(Machinery.WIND_GENERATOR, side=BlockSync.SIDE_CLIENT)
client_modelentity_pool = {}  # type: dict[tuple[int, int, int], str]
client_modelentity_paddle_pool = {}  # type: dict[tuple[int, int, int], int]
client_modelentity_rot_speed_pool = {}  # type: dict[tuple[int, int, int], float]


def get_layer(x, y, z):
    # type: (int, int, int) -> int
    _, aux = CF.CreateBlockInfo(LEVEL_ID).GetBlock((x, y, z)) or (None, 0)
    return (aux & 0b1100) >> 2


def update_wind_generator_render(entity_id, x, y, z, paddle_type):
    # type: (str, int, int, int, int | None) -> None
    pos = (x, y, z)
    _, aux = CF.CreateBlockInfo(LEVEL_ID).GetBlock((x, y, z)) or (None, 0)
    facing = aux & 0b11
    layer = (aux & 0b1100) >> 2
    is_conn_east = bool(aux & 0b00010000)
    is_conn_north = bool(aux & 0b00100000)
    is_conn_south = bool(aux & 0b01000000)
    is_conn_west = bool(aux & 0b10000000)
    if layer != 0:
        return

    if paddle_type is not None:
        last_paddle_type = client_modelentity_paddle_pool.get(pos)
        if last_paddle_type != paddle_type:
            client_modelentity_paddle_pool[pos] = paddle_type
            texture = {
                PaddleEnum.PADDLE_EMPTY: "textures/models/wind_generator_empty_texture",
                PaddleEnum.PADDLE_IRON: "textures/models/wind_generator_ironpaddle_texture",
                PaddleEnum.PADDLE_STEEL: "textures/models/wind_generator_steelpaddle_texture",
            }.get(paddle_type, "textures/models/wind_generator_empty_texture")
            CF.CreateActorRender(LEVEL_ID).AddTextureToOneActor(entity_id, 'default', texture)
            CF.CreateActorRender(entity_id).RebuildRenderForOneActor()

    IS_BASE_BLOCK.set_to_entity(entity_id, 1)
    FACE.set_to_entity(entity_id, facing)
    WIRE_CONNECT_EAST.set_to_entity(entity_id, float(is_conn_east))
    WIRE_CONNECT_SOUTH.set_to_entity(entity_id, float(is_conn_south))
    WIRE_CONNECT_NORTH.set_to_entity(entity_id, float(is_conn_north))
    WIRE_CONNECT_WEST.set_to_entity(entity_id, float(is_conn_west))


def set_anim_speed(entity_id, x, y, z, rot_speed):
    # type: (str, int, int, int, float) -> None
    pos = (x, y, z)
    last_rot_speed = client_modelentity_rot_speed_pool.get(pos)
    if last_rot_speed is not None and abs(last_rot_speed - rot_speed) < 0.000001:
        return
    client_modelentity_rot_speed_pool[pos] = rot_speed
    ANIM_SPEED.set_to_entity(entity_id, rot_speed)


def create_model_entity(x, y, z):
    # type: (int, int, int) -> str
    res = GetClient().CreateClientEntityByTypeStr('skybluetech:wind_generator_model', (x, y, z), (0, 0))
    if res is None:
        raise ValueError("WindGenerator error: Create ModelEntity failed")
    old = client_modelentity_pool.pop((x, y, z), None)
    if old is not None:
        destroy_model_entity(x, y, z)
    client_modelentity_pool[(x, y, z)] = res
    client_modelentity_paddle_pool[(x, y, z)] = PaddleEnum.PADDLE_EMPTY
    client_modelentity_rot_speed_pool[(x, y, z)] = 0.0
    CF.CreateModel(res).SetEntityShadowShow(False)
    return res


def destroy_model_entity(x, y, z):
    # type: (int, int, int) -> None
    client_modelentity_paddle_pool.pop((x, y, z), None)
    client_modelentity_rot_speed_pool.pop((x, y, z), None)
    entity_id = client_modelentity_pool.pop((x, y, z), None)
    if entity_id is not None:
        GetClient().DestroyClientEntity(entity_id)


@ClientBlockUseEvent.Listen(priority=10)
def onClickWindGenerator(event):
    # type: (ClientBlockUseEvent) -> None
    if event.blockName != Machinery.WIND_GENERATOR:
        return
    layer = get_layer(event.x, event.y, event.z)
    if layer == 0:
        return
    base_y = event.y - layer
    base_name, base_aux = CF.CreateBlockInfo(LEVEL_ID).GetBlock(
        (event.x, base_y, event.z)
    ) or (None, 0)
    if base_name != Machinery.WIND_GENERATOR or ((base_aux & 0b1100) >> 2) != 0:
        return
    # 同步改写 _orig 使 priority=0 的 define.py 把 _RUNTIME.GPos 记录为基座坐标。
    event.y = base_y
    event.aux = base_aux
    event._orig["y"] = base_y
    event._orig["aux"] = base_aux


@asModBlockLoadedListener(Machinery.WIND_GENERATOR)
def onWindGeneratorLoaded(event):
    # type: (ModBlockEntityLoadedClientEvent) -> None
    layer = get_layer(event.posX, event.posY, event.posZ)
    if layer != 0:
        return
    entity_id = create_model_entity(event.posX, event.posY, event.posZ)
    update_wind_generator_render(entity_id, event.posX, event.posY, event.posZ, None)
    WindGeneratorStatesRequest(event.posX, event.posY, event.posZ).send()


@asModBlockRemovedListener(Machinery.WIND_GENERATOR)
def onWindGeneratorRemoved(event):
    # type: (ModBlockEntityRemoveClientEvent) -> None
    destroy_model_entity(event.posX, event.posY, event.posZ)


@WindGeneratorStatesUpdate.Listen()
def onWindGeneratorStateUpdated(event):
    # type: (WindGeneratorStatesUpdate) -> None
    entity_id = client_modelentity_pool.get((event.x, event.y, event.z))
    if entity_id is None:
        return
    set_anim_speed(entity_id, event.x, event.y, event.z, event.rot_speed)
    update_wind_generator_render(
        entity_id, event.x, event.y, event.z, event.paddle_type
    )
