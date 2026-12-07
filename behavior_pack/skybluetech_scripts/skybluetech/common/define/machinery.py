# coding=utf-8
from .id_enum.machinery import Machinery


# Number of cells occupied when one machine item places its base.
LAYERED_MACHINE_HEIGHTS = {
    Machinery.RF_REPEATER_PLANT: 3,
    Machinery.WIND_GENERATOR: 3,
    Machinery.TESLA_PLANT: 3,
    Machinery.DEEPSLATE_LAVA_VIBRATOR: 2,
    Machinery.INDUSTRIAL_CENTRIFUGE: 2,
    Machinery.MINER: 2,
}

# Additional non-vertical secondary cells occupied relative to the placed base.
LAYERED_MACHINE_EXTRA_OFFSETS = {
    Machinery.MINER: (
        (0, 0, -1),
        (0, 0, 1),
        (-1, 0, 0),
        (1, 0, 0),
    ),
}


class EnergyIOMode:
    INPUT = 0
    OUTPUT = 1
    NONE = 2
