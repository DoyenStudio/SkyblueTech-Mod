# coding=utf-8
from skybluetech_scripts.tooldelta.srv import GetBlockEntityDataComp

from skybluetech_scripts.skybluetech.common.define.id_enum import FluidPipe, fluids
from skybluetech_scripts.skybluetech.common.misc.transmitter import TransmitterType
from ..base.define import BaseNetwork, BaseAccessPoint

INT32 = 1 << 32

# TRANSFER_SPEED_MAPPING = (None, 100, 400, 1600, 6400, 14000)
TRANSFER_SPEED_MAPPING = {
    FluidPipe.ACIDPROOF: 100,
    FluidPipe.BRONZE: 100,
    FluidPipe.CHEMICAL: 100,
    FluidPipe.CUPRONICKEL: 60,
    FluidPipe.ULTRAHEATINUM: 100,
}
CAPACITY_MAPPING = {
    FluidPipe.ACIDPROOF: 1000,
    FluidPipe.BRONZE: 1000,
    FluidPipe.CHEMICAL: 1000,
    FluidPipe.CUPRONICKEL: 1000,
    FluidPipe.ULTRAHEATINUM: 1000,
}
FLUID_PIPE_CAN_TRANSMIT_FLUID_MAPPING = {
    FluidPipe.ACIDPROOF: lambda f: (
        f in fluids.Common.all_sub() or f in fluids.Acid.all_sub()
    ),
    FluidPipe.BRONZE: lambda f: f in fluids.Common.all_sub(),
    FluidPipe.CHEMICAL: lambda f: (
        f in fluids.Common.all_sub()
        or f in fluids.Acid.all_sub()
        or f in fluids.Alkali.all_sub()
        or f in fluids.Chemical.all_sub()
    ),
    FluidPipe.CUPRONICKEL: lambda f: (
        f in fluids.Common.all_sub() or f in fluids.HotFluid.all_sub()
    ),
    FluidPipe.ULTRAHEATINUM: lambda f: (
        f in fluids.Common.all_sub()
        or f in fluids.HotFluid.all_sub()
        or f in fluids.ExtremeHotFluid.all_sub()
    ),
}


class FluidPipeNetwork(BaseNetwork["FluidPipeAccessPoint"]):
    network_type = TransmitterType.FLUID_PIPE

    def __init__(self, dim, group_inputs, group_outputs, nodes, transmitter_id):
        super(FluidPipeNetwork, self).__init__(
            dim, group_inputs, group_outputs, nodes, transmitter_id
        )
        self.capacity = self.calc_capacity(transmitter_id)
        self.fluid_id = None
        self.fluid_volume = 0.0
        self._data_store_node = None
        self._persisted_fluid = None
        self.load_network_data()

    @classmethod
    def calc_transfer_speed(cls, block_name):
        return TRANSFER_SPEED_MAPPING.get(block_name, 1) * 5

    @classmethod
    def calc_capacity(cls, block_name):
        return CAPACITY_MAPPING.get(block_name, 1)

    def flush_from(self, other):
        super(FluidPipeNetwork, self).flush_from(other)
        self._data_store_node = None
        self._persisted_fluid = None

    def get_data_store_node(self):
        node = self._data_store_node
        if node is None:
            node = min(
                self.nodes, key=lambda pos: pos[0] * INT32 * INT32 + pos[1] * INT32 + pos[2]
            )
            self._data_store_node = node
        return node

    def load_network_data(self):
        b = GetBlockEntityDataComp().GetBlockEntityData(
            self.dim,
            self.get_data_store_node(),
        )
        if b is not None:
            self.fluid_id = b["fluid_id"]
            self.fluid_volume = b["fluid_volume"] or 0.0
            if self.fluid_id is None or self.fluid_volume <= 0:
                self.fluid_id = None
                self.fluid_volume = 0.0
            self._persisted_fluid = (self.fluid_id, self.fluid_volume)

    def save_network_data(self):
        if self.fluid_id is None or self.fluid_volume <= 0:
            self.fluid_id = None
            self.fluid_volume = 0.0
        state = (self.fluid_id, self.fluid_volume)
        if state == self._persisted_fluid:
            return
        b = GetBlockEntityDataComp().GetBlockEntityData(
            self.dim,
            self.get_data_store_node(),
        )
        if b is not None:
            b["fluid_id"] = self.fluid_id
            b["fluid_volume"] = self.fluid_volume
            self._persisted_fluid = state

    def __repr__(self):
        return "FluidPipeNetwork({}, {}, {})".format(
            self.dim, self.group_inputs, self.group_outputs
        )


class FluidPipeAccessPoint(BaseAccessPoint["FluidPipeNetwork"]):
    def __repr__(self):
        return "FluidPipeAP({}, {}, {}, {}, {})".format(
            self.dim, self.x, self.y, self.z, self.access_facing
        )
