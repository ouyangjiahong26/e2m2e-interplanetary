# e2m2e-interplanetary

行星际借力与低推力预设计工具集，依赖 e2m2e 的动力学与数值能力。本仓库承接从 e2m2e 迁出的行星际多借力链搜索与 Sims-Flanagan 多段低推力预设计能力，包含入口类、请求响应模型、算法模块、测试与文档。

## 包内容

- `Interplanetary` 类与两个工具方法：`mission_architecture_search`、`low_thrust_preliminary`。
- 请求与响应模型：`e2m2e_interplanetary.models`。
- 算法模块：`e2m2e_interplanetary.algorithm.transfer`，包含 MGA 链搜索、MGA 精化、飞越几何、Sims-Flanagan 单 leg 与多 leg 求解、SEP 功率与 Edelbaum 模型、NLP 描述与 SLSQP 适配，以及 `multisegment` 多段框架。
- 文档：`docs/guide/interplanetary.md` 与 `GLOSSARY.md`。

本仓库只提供 Python 包入口与工具元数据，不包含 CLI、MCP 服务端与 sidecar 适配器。工具方法带 `mcp_exposed` 元数据，工具面扫描沿用 e2m2e 的 `tool_inventory`。

## 依赖与安装

运行需要 e2m2e 提供星历动力学、内核管理、物理常量、Lambert、Q-law 开普勒换算、霍曼常数、推力弧、SLSQP 状态换算与 Kepler/STM 积分绑定，版本下限见 `pyproject.toml`。SPICE 内核目录通过 `SPICE_KERNEL_DIR` 环境变量或 `e2m2e.api.config.Config` 的 `kernel_dir` 指定。

```bash
python -m pip install -e .
```

## 使用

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
```

低推力预设计示例与输出判读见 [docs/guide/interplanetary.md](docs/guide/interplanetary.md)。

## 验证

```bash
export SPICE_KERNEL_DIR=/path/to/e2m2e/kernels
python -m pytest
```

测试依赖 e2m2e 的数值内核与 SPICE 内核，缺少内核或原生符号的用例自动跳过。

## 来源与许可

代码、测试与文档迁自 `ouyangjiahong26/e2m2e`，按 Apache License 2.0 授权，许可见 `LICENSE`，来源说明见 `NOTICE`。
