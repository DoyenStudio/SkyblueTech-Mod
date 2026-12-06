# coding=utf-8
STORE_RF_MAX = 16000
RF_PER_BLOCK = 5
MAX_BLOCKS = 128

TICKS_PER_SECOND = 20.0
MAX_SPEED_BLOCKS_PER_SEC = 4.0
MAX_SPEED_PER_TICK = MAX_SPEED_BLOCKS_PER_SEC / TICKS_PER_SECOND

# 平滑加减速与靠近目标时的缓动参数
ACCEL_PER_TICK = 0.035
DECEL_DISTANCE = 0.85
STOP_EPSILON = 0.008
VELOCITY_EPSILON = 0.004

# 供电比例平滑系数（避免离散线缆充能节拍导致悬停微抖）
POWER_RATIO_SMOOTH = 0.35

# PhysX 刚体摩擦参数（低接触摩擦配合 PhysXPostSimulateClientEvent 防抖随动，避免与玩家控制器互搏）
PHYSX_STATIC_FRICTION = 0.05
PHYSX_DYNAMIC_FRICTION = 0.05
PHYSX_RESTITUTION = 0.0
PHYSX_REMOTE_SYNC_DISTANCE = 80.0

MAGNET_STRUCTURE_ENTITY = "skybluetech:magnet_structure"
IRON_BLOCK = "minecraft:iron_block"
DIAMOND_BLOCK = "minecraft:diamond_block"

# 电磁铁方块实体持久化键
K_REDSTONE_STRENGTH = "em_rs"
K_ACTIVE_LIFECYCLE = "em_lc"
K_HELD_BLOCK_COUNT = "em_cnt"
K_HELD_STROKE = "em_stroke"
K_HELD_DIR = "em_dir"

# 载体实体 ExtraData 持久化键
K_ENTITY_RECORD = "st_magnet_record"
K_ENTITY_RUNTIME = "st_magnet_runtime"
