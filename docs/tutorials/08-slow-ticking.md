# 低性能模式（SlowTicking）兼容指南

[返回手册](../README.md) · [第一台机器](02-first-machine.md) · [配方机器与发电机](03-recipe-machines.md)

主模组新增了面向全局模拟 tick 的**低性能模式（SlowTicking）**。开启后，支持低频调度的机器不再逐 tick 执行业务回调，而是由调度器累计有效模拟刻，每 **5 tick** 统一合批派发一次（或按机器声明的到期刻提前派发），以降低大型产线和低性能设备上的脚本开销。

本指南说明低性能模式的工作机制、机器接入与兼容方法、基类自动处理边界及常见注意事项，面向主模组维护者与附属开发者。源码参考：[slow_ticking.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/core/slow_ticking.py)、[event_dispatcher.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/core/event_dispatcher.py)、[pool.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/core/pool.py)、[event_listener.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/listeners/event_listener.py)。

## 机制概览

### 1. 前提：全局模拟 tick（`use_global_tick = True`）

SlowTicking **只对启用全局模拟 tick 的机器生效**。

- `BaseMachine.use_global_tick` 默认为 `False`；`Processor`、`BaseGenerator`（含 `GeneratorProcessor`）与 `HeatCtrl` 已将其设为 `True`。
- 当机器类的 `use_global_tick = True` 时：
  - 实例加载后登记到 `pool` 的全局调度表，由 `OnSimTickServerEvent` 统一驱动 `handler.CallOnTickingHandlers(global_tick=True)`。
  - 行为包方块 JSON 应将 `"netease:block_entity"` 设为 `{"tick": false}`，避免引擎额外派发原生 `ServerBlockEntityTickEvent`。
  - 即使旧存档中残留引擎 `_tick=1` 标记，[event_listener.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/listeners/event_listener.py) 中的 `on_block_entity_tick` 也会跳过 `use_global_tick = True` 的机器，不会重复执行；如需清除已加载旧机器的引擎标记，可在游戏内由管理员执行 `/sybluetech:correct_tick`（见 [correct_tick.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/commands/correct_tick.py)）。
- 若 `use_global_tick = False`（仍由方块实体 tick 驱动），即使订阅了 `SubscribeOnSlowTicking`，调度器也不会攒刻，而是每 tick 立即以 `elapsed_ticks = 1` 调用回调。

### 2. 攒刻、到期唤醒与开关

- **合批窗口**：`slow_ticking.INTERVAL = 5`。低性能模式开启时，全局调度每经过一个模拟刻为已订阅 `ON_SLOW_TICKING` 的机器累计 1 刻；当满足以下任一条件时，调用 `CallOnSlowTickingHandlers(elapsed_ticks)` 并清空待结算计数：
  1. 累计刻数达到机器通过 `LimitSlowTickDelay(ticks)` 设置的到期刻；
  2. 全局相位走满 5 tick，统一派发所有待结算机器；
  3. 发生状态边界前的强制结账（`FlushSlowTicks()`）、区块卸载（`ChunkAcquireDiscardedServerEvent`）或玩家切换模式。
- **默认状态与开关**：存档默认开启低性能模式，持久化在关卡 `ExtraData` 的 `skybluetech:low_performance_mode` 键下。客户端在“蔚蓝科技 - 工厂设置”中提供开关，**仅房主或管理员**可修改；切换时会先结清所有机器已积累的有效刻，再广播新状态。
- **关闭低性能模式时**：每次全局 tick 直接以 `elapsed_ticks = 1` 派发 `ON_SLOW_TICKING`。因此兼容代码只需对任意正整数 `elapsed_ticks >= 1` 正确工作，即可同时兼容开启与关闭两种模式。
- **异常隔离与实例清理**：合批派发与区块卸载结账均使用 `flush_safely`，单台机器异常不会阻断其他机器。机器破坏（`PopMachineStrict`）或重载替换旧实例时会丢弃旧实例的待结算计数。

## 事件分发器接口

以下方法均位于机器实例的 `self.handler`（`MachineEventDispatcher`，已由 `server.export.machinery` 导出）：

| 方法 | 回调签名 | 用途与行为 |
| --- | --- | --- |
| `SubscribeOnSlowTicking(handler)` | `handler(elapsed_ticks)` | 订阅低频 tick；订阅前自动 `FlushSlowTicks()`。`elapsed_ticks` 为本次待结算的有效模拟刻数（正整数）。 |
| `UnsubscribeOnSlowTicking(handler)` | — | 取消低频 tick 订阅；取消前自动 `FlushSlowTicks()`。 |
| `SubscribeOnPeriodicTicking(handler, interval, first_tick=None)` | `handler()` | 固定每隔 `interval` 刻执行一次无参回调；内部自动倒计时并用 `LimitSlowTickDelay` 卡点唤醒。`first_tick` 默认为 `interval`，设为 `1` 可在加载后下一刻首次触发。 |
| `LimitSlowTickDelay(ticks)` | — | 请求从上次结算起最多再过 `ticks` 刻就提前派发；同一台机器多个请求取最小值。**每次派发 `ON_SLOW_TICKING` 时会自动清零**，若后续仍需精准到期，必须在回调中重新调用。 |
| `FlushSlowTicks()` | — | 立即按旧状态结清本机当前已积累的有效刻；若无待结算刻则为空操作。 |

> 说明：截至当前工作区，主模组内部用于非配方加工机的 `BatchWorkControl`（[upgrade_control.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/basic/upgrade_control.py)）以及 `SetLowPerformanceMode` / `slow_ticking.pending_ticks` 尚未加入 `server.export.machinery` 的正式导出列表。附属开发应基于已导出的 `BaseMachine.use_global_tick`、`self.handler` 方法及 `Processor` / `GeneratorProcessor` 编写兼容逻辑。

## 基类已自动处理的部分

### 1. `Processor` 与 `GeneratorProcessor`

- **`Processor`**（[processor.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/basic/processor.py)）：
  - 默认 `use_global_tick = True`。
  - 若子类**未覆写 `_processor_on_ticking` 且未覆写 `ProcessOnce`**，构造时自动订阅 `SubscribeOnSlowTicking`：完工前的多个运行刻合并为一次 `PayWorkTicks` 与进度扣减，跨批结算的那一刻仍走 `_process_one_tick()`，保留逐刻取整电费与速度升级余量。
  - 若子类覆写了 `_processor_on_ticking` 或 `ProcessOnce`（例如热机或多方块专用扣费逻辑），会自动退回逐刻 `SubscribeOnTicking`，避免破坏子类语义。
- **`GeneratorProcessor`**（[generator_processor.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/basic/generator_processor.py)）：
  - 继承 `BaseGenerator.use_global_tick = True`。
  - 构造时先取消 `BaseGenerator` 的逐刻回调；若子类**未覆写 `_generator_processor_on_ticking`**，自动订阅 `SubscribeOnSlowTicking`，按 `reduce_ticks * elapsed_ticks` 合批发电并衔接下一批燃料（安装自动停机升级 `GENERIC_AUTOSTOP` 时按刻循环，保留满电即停边界）；若子类覆写了该方法，则自动退回 `SubscribeOnTicking`。
- **`BaseGenerator`**（[base_generator.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/basic/base_generator.py)）：
  - 已设 `use_global_tick = True`，但自身仍订阅逐刻 `SubscribeOnTicking(self._base_generator_on_ticking)`。自定义发电机若要接入低性能模式，需先 `self.handler.UnsubscribeOnTicking(self._base_generator_on_ticking)`，再订阅 `SubscribeOnSlowTicking`（参考 [thermal_generator.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/thermal_generator.py)）。

### 2. 框架内置的自动 `FlushSlowTicks()` 边界

在以下事件和基类入口处，主模组已自动结清当前机器的待结算刻，子类无需重复调用：

- `SubscribeOnSlowTicking` / `UnsubscribeOnSlowTicking`；
- `BaseMachine.SetDeactiveFlag` / `UnsetDeactiveFlag`（仅在标志实际变化时）；
- `BaseMachine.TakeoutPower`；
- `ItemContainer.PushItem` 以及物品槽变更分发 `CallOnSlotUpdateHandlers`；
- `MultiFluidContainer._add_fluid_to_slots` 以及流体增减分发 `CallOnAddedFluidHandlers` / `CallOnReducedFluidHandlers`；
- `UpgradeControl.AddPower`（有待结算刻且将触及缺电、满容或下一批完工边界时按需结账，稳态连续供电时保留合批机会）；
- `MultiBlockStructure.SetStructureDestroyed` / `UnsetStructureDestroyed`；
- 区块卸载 `ChunkAcquireDiscardedServerEvent`（先 `flush_safely` 再移除实例）。

## 自定义机器接入模式

### 模式 A：标准配方机器（零代码改写）

直接继承 `Processor` 或 `GeneratorProcessor`，不覆写 `_processor_on_ticking`、`ProcessOnce` 或 `_generator_processor_on_ticking`，并将行为包方块 JSON 的方块实体组件写为：

```json
"netease:block_entity": {
  "tick": false
}
```

即可自动接入全局 tick 与低性能模式。

### 模式 B：固定周期逻辑（`SubscribeOnPeriodicTicking`）

适合每 N 刻执行一次的采样、分流、排放或周期触发逻辑（参考主模组 [fluid_splitter.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/fluid_splitter.py)、[item_splitter.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/item_splitter.py)、[redstoneflux_brake.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/redstoneflux_brake.py)、[tesla_plant.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/tesla_plant.py)）：

```python
@m.RegisterMachine
class STDBPeriodicSampler(m.BaseMachine):
    block_name = "stdb:periodic_sampler"
    use_global_tick = True

    def __init__(self, dim, x, y, z, block_entity_data):
        super(STDBPeriodicSampler, self).__init__(dim, x, y, z, block_entity_data)
        # 每 20 tick 执行一次；若希望加载后第 1 tick 先触发一次，传 first_tick=1
        self.handler.SubscribeOnPeriodicTicking(self._sample_once, 20)

    def _sample_once(self):
        pass
```

### 模式 C：带内部倒计时或连续收支（`SubscribeOnSlowTicking`）

适合按刻累计时间、持续耗电产液/发电或自定义进度推进的机器（参考 [air_vent.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/air_vent.py)、[hydroponic_bed.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/hydroponic_bed.py)、[charger.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/charger.py)、[seawater_pump.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/seawater_pump.py)、[energy_cube.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/energy_cube.py)）：

```python
WORK_INTERVAL = 20
WORK_POWER = 40

@m.RegisterMachine
class STDBTimedWorker(m.PowerControl, m.GUIControl):
    block_name = "stdb:timed_worker"
    use_global_tick = True
    store_rf_max = 10000
    running_power = WORK_POWER

    def __init__(self, dim, x, y, z, block_entity_data):
        super(STDBTimedWorker, self).__init__(dim, x, y, z, block_entity_data)
        self.ticks = 0
        self.handler.SubscribeOnSlowTicking(self._on_slow_tick)
        self.handler.LimitSlowTickDelay(WORK_INTERVAL - self.ticks)

    def _on_slow_tick(self, elapsed_ticks=1):
        if self.IsActive():
            self.ticks += elapsed_ticks
        if self.ticks >= WORK_INTERVAL:
            self.ticks -= WORK_INTERVAL
            if self.PowerEnough():
                self.ReducePower()
                self.do_work()
        # 每次派发后 deadline 会清零，必须按最新剩余刻数重新声明
        self.handler.LimitSlowTickDelay(max(1, WORK_INTERVAL - self.ticks))
```

若每次操作是连续扣电和连续产出（如水泵抽液、能量立方按刻向外推送、发电机按刻燃煤），应先按当前存量/空槽容量算出本轮实际可执行刻数 `ticks = min(elapsed_ticks, ...)`，再一次性扣减 `power * ticks` 并提交产出，避免临近满槽或电量不足时多扣或少扣；若需要跨多次周期，可用 `while elapsed_ticks > 0:` 或 `divmod` 分段推进。

### 模式 D：继续使用 `SubscribeOnTicking` 或混用

需要逐刻驱动实体物理、高频视觉效果，或依赖复杂逐刻状态机的逻辑，可保留 `SubscribeOnTicking`（同时仍建议设 `use_global_tick = True` 与 `"tick": false`，消除原生方块实体 tick 开销）。同一台机器也可同时订阅 `SubscribeOnTicking` 和 `SubscribeOnSlowTicking`，例如主模组 [industrial_fan.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/industrial_fan.py) 将实时风力推实体留在逐刻回调，将风道范围缓存失效放到低频回调。

## 兼容检查与常见陷阱

1. **自定义状态突变或外部读写入口前，手动调用 `FlushSlowTicks()`**
   - 如果机器覆写了 `AddPower`、`GetEnergyTransferLimits`、`GetFluidOutputSlotsForFace`、`on_player_interact_with_bucket`，或存在自定义工作模式切换、开关切换、邻接方块变化刷新等操作，必须先调用 `self.handler.FlushSlowTicks()` 再修改状态或返回外部查询结果，确保此前经过的刻按旧状态结算（参考 [seawater_pump.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/seawater_pump.py)、[energy_cube.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/energy_cube.py)、[effluent_outfall.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/effluent_outfall.py)）。
2. **不要假设 `elapsed_ticks` 恒等于 5**
   - 关闭低性能模式时 `elapsed_ticks == 1`；提前到期、强制 flush、区块卸载或切换开关时可能是 `1` 到 `4` 的任意值。
3. **到期唤醒必须在每次回调后重设**
   - `CallOnSlowTickingHandlers` 派发前会把 `slow_tick_deadline` 重置为 `None`。仅在 `__init__` 里调用一次 `LimitSlowTickDelay` 只对第一轮有效。
4. **不要漏配 `use_global_tick = True` 与 JSON 的 `"tick": false`**
   - 漏掉 `use_global_tick = True` 会导致无法进入低性能模式合批；漏掉 JSON 的 `"tick": false` 会让引擎继续派发被丢弃的原生方块实体 tick 事件。
5. **持久化节流需兼容低频窗口**
   - 如果机器为减少 `bdata` 写入而做了内存缓存（例如每 20 刻写盘一次），在低性能模式下需确认低频窗口边界和区块卸载 `flush` 时能把最新状态写回 `bdata`（参考 [thermal_generator.py](../../behavior_pack/skybluetech_scripts/skybluetech/server/machinery/thermal_generator.py) 的 `burn_seconds_left` setter）。
6. **客户端动画流畅度属于预期权衡**
   - 低性能模式下服务端同步频率降至每 5 tick 一次，客户端进度条或能量条会呈阶梯状刷新，这是设计预期，无需为了平滑动画把机器退回逐刻 tick。

## 游戏内验收清单

以下为接入或修改低性能模式兼容后的手工回归项（仅在游戏 Python 2.7.13 环境验证；静态代码核对不能代替游戏实测）：

| 场景 | 预期 |
| --- | --- |
| 分别在开启（默认）和关闭低性能模式下运行同一台机器 | 配方/工作总耗时、总耗电或发电量、总产物完全一致 |
| 机器运行中途由房主/管理员切换工厂设置“低性能模式” | 切换瞬间结清待结算刻；进度、电量与库存无跳变、无丢料或复制；普通成员尝试切换被拒绝并回弹开关状态 |
| 机器运行中途发生外部交互（插拔升级卡、投料/抽料、输液/抽液、通断电、桶交互、切换模式） | 先按旧状态结算此前有效刻，再按新状态运行，无跨状态错算 |
| 使用 `SubscribeOnPeriodicTicking` 或 `LimitSlowTickDelay` 的机器 | 在精确到期刻触发，不晚于既定周期，也不重复触发 |
| 在未满 5 tick 窗口时远离卸载区块并重返，或保存退出重进 | 卸载前已结账并落盘；重载后进度、能量、流体与状态标志连续 |
| 新放置机器与旧存档迁移机器 | 新放置机器不触发多余的 `ServerBlockEntityTickEvent`；旧存档执行 `/sybluetech:correct_tick` 后清理已加载机器的 `_tick` 标记且运行正常 |
