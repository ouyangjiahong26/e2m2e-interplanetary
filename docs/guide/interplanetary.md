# 行星际借力与低推力预设计

本仓库提供两个工具：`mission_architecture_search` 在多段借力链上做网格搜索，`low_thrust_preliminary` 做多段低推力预设计。两个方法挂在 `Interplanetary` 类上。

## 选哪个工具

| 你的问题 | 用 |
| --- | --- |
| 多段天体序列上有没有可行的借力链 | `mission_architecture_search` |
| 连续小推力，先要质量预算与中冲量剖面 | `low_thrust_preliminary` |

构造 `Interplanetary()` 时传入 `e2m2e.api.config.Config` 可以指定 SPICE 内核目录。默认内核目录取 `SPICE_KERNEL_DIR` 环境变量或相对目录 `kernels`。请求校验失败时抛出 `OrbitError`，错误码为 `INVALID_PARAMS`。

## 多段借力架构搜索

```python
from e2m2e_interplanetary import Interplanetary

result = Interplanetary().mission_architecture_search(
    body_sequence=["EARTH", "VENUS"],
    launch_window=[2470541.5, 2470543.5],
    launch_window_step_days=1.0,
    leg_tof_ranges=[[100.0, 110.0]],
    leg_tof_step_days=5.0,
    min_flyby_pericenter_km=[],
    top_n=3,
)
print(result.status.name, result.cause.name, len(result.candidates))
for candidate in result.candidates:
    print(candidate.launch_epoch_jd_tdb, candidate.total_delta_v_km_s)
```

维度关系：`body_sequence` 每多一个天体，`leg_tof_ranges` 多一段，`min_flyby_pericenter_km` 给中间天体各一项，所以它比天体序列少二。相邻两段在该天体的双曲余速按 `v_inf_match_tol_km_s` 匹配。窗口内没有可闭合的链时返回 `INFEASIBLE`，候选为空。

## 低推力预设计

`conic` 档是二体初猜，仅作快速筛选，使用前仍须按 e2m2e 的安装指南准备 SPICE 内核环境：

```python
import math

from e2m2e.data.constants import AU_KM, Datum
from e2m2e_interplanetary import Interplanetary

mu_sun = Datum.DE440.sun_gm
r1, r2 = AU_KM, 1.5 * AU_KM
v1, v2 = math.sqrt(mu_sun / r1), math.sqrt(mu_sun / r2)
tof = math.pi * math.sqrt(((r1 + r2) / 2.0) ** 3 / mu_sun)

result = Interplanetary().low_thrust_preliminary(
    backend="conic",
    departure_state=[r1, 0.0, 0.0, 0.0, v1, 0.0],
    nodes=[{"kind": "rendezvous", "state": [-r2, 0.0, 0.0, 0.0, -v2, 0.0]}],
    leg_tofs_s=[tof],
    mu_km3_s2=mu_sun,
    initial_mass_kg=1000.0,
    propulsion={"isp_s": 3000.0, "t_max_n": 5.0},
    n_segments=6,
    guess="edelbaum",
)
print(result.status.name, result.delta_v_total_km_s, result.fuel_kg, result.n_iter)
```

`n_segments` 是每段的等分中冲量段数。段数越多离散误差越小，非线性规划也越难收敛。

`ephemeris` 档使用 e2m2e 的星历 N 体动力学，必须同时提供 `epoch`、`bodies` 与 `origin`，内核按配置的内核目录经 e2m2e 的设计内核加载器加载。`conic` 档不接受星历上下文。

## 工具元数据与进度

两个方法带 `mcp_exposed(request_model=..., long_running=True)` 元数据，可以经 `e2m2e.api.facade.tool_inventory(Interplanetary())` 取得工具清单。进程内调用可传 `progress_callback`，形状为 `cb(fraction, message)`，回调失败不中断计算。

## 输出判读

`mission_architecture_search` 的 `candidates` 每项是 `MgaChainCandidate`：`launch_epoch_jd_tdb`、`leg_tofs_days`、首末段双曲余速、`total_delta_v_km_s`，`flybys` 给各借力点的双曲余速、转角、近心点半径与借力前后的日心 Tisserand 参数。

`low_thrust_preliminary` 的返回按段给：`delta_v_total_km_s`、`fuel_kg`、`final_mass_kg`、`legs`（`impulses_km_s`、`impulse_times_s`、`node_times_s`、`matchpoint_residual`）与 `n_iter`。

## 失败处理

- 搜索类不可行：返回 `INFEASIBLE` 等状态，不抛异常。
- 序列长度与区间长度不一致：请求校验拒绝，报 `INVALID_PARAMS`。
- 低推力不收敛或约束冲突：返回状态三元组，`message` 说明结局。
- 缺内核：需要星历的调用会报错并列出缺失文件。
