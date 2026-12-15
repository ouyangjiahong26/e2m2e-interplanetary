"""行星际借力与低推力预设计接口类。

``Interplanetary`` 是独立包 ``e2m2e-interplanetary`` 的入口类，提供
``mission_architecture_search`` 与 ``low_thrust_preliminary`` 两个工具方法。
方法上的 ``mcp_exposed`` 标记保留工具元数据，数值内核与共享能力依赖 e2m2e。
进程内调用方直接构造 ``Interplanetary()``，运行配置经 ``Config`` 注入。
"""

from __future__ import annotations

import contextlib
import math
from collections.abc import Callable

import numpy as np
from e2m2e.api.config import Config
from e2m2e.api.facade import ProgressCallback, mcp_exposed
from e2m2e.api.serialization import (
    invalid_params_orbit_error,
    tool_failure_orbit_error,
)
from e2m2e.data.constants import SECONDS_PER_DAY
from e2m2e.status import ConvergenceState, FailureCause
from pydantic import ValidationError

from .models import (
    LowThrustFlybyInfo,
    LowThrustLegInfo,
    LowThrustPreliminaryRequest,
    LowThrustPreliminaryResponse,
    MgaChainCandidate,
    MgaFlybyInfo,
    MissionArchitectureSearchRequest,
    MissionArchitectureSearchResponse,
    OrbitError,
)

__all__ = ["Interplanetary", "ProgressCallback"]


def _emit_progress(
    callback: ProgressCallback | None, fraction: float, message: str | None = None
) -> None:
    """进度上报安全垫：无回调直通。回调异常吞掉（进度失败不中断计算）。"""
    if callback is None:
        return
    with contextlib.suppress(Exception):
        callback(fraction, message)


def _grid_progress(
    callback: ProgressCallback | None, total: int, label: str
) -> Callable[[int], None] | None:
    """网格搜索 delta 回调转 fraction 回调的适配器。

    搜索内核每完成一个网格任务发一次 ``delta``。映射到 (0.1, 0.9) 区间，起止两端
    由调用方上报。无回调返回 None（零开销直通）。
    """
    if callback is None:
        return None
    total = max(total, 1)
    seen = [0]

    def on_delta(delta: int) -> None:
        seen[0] += delta
        done = min(seen[0], total)
        _emit_progress(callback, 0.1 + 0.8 * done / total, f"{label} {done}/{total}")

    return on_delta


def _mga_search_progress(
    callback: ProgressCallback | None, total: int
) -> Callable[[int], None] | None:
    """MGA 网格搜索 delta 回调转 fraction 回调的适配器。

    ``algorithm/transfer/mga.search_mga_chains`` 每完成一个 (发射历元, leg)
    批量求解发一次 ``delta=1``。无回调返回 None（零开销直通）。
    """
    return _grid_progress(callback, total, "MGA 网格搜索")


#: J2000 历元（2000-01-01 12:00:00 TDB）的 JD_TDB。ET 秒 = (JD_TDB - 该值)·86400
#: （ADR 0015：ET 即 TDB 秒，与 e2m2e 的 JD 定义同源）。
_JD_TDB_AT_J2000: float = 2451545.0


def _jd_tdb_to_et(jd_tdb: float) -> float:
    """把 JD_TDB 换算为 SPICE ET 秒（纯算术）。"""
    return (float(jd_tdb) - _JD_TDB_AT_J2000) * SECONDS_PER_DAY


def _inclusive_step_grid(start: float, end: float, step: float) -> list[float]:
    """``[start, end]`` 上含 start、按 ``step`` 进给、不超过 end 的等差网格。

    调用方保证 ``end > start`` 且 ``step > 0``（请求模型已校验步长正、端点序）。
    末点因浮点误差略小于 end 属预期：网格只保证落在窗口内。
    """
    n_points = int(math.floor((end - start) / step)) + 1
    return [start + k * step for k in range(n_points)]


class Interplanetary:
    """行星际借力与低推力预设计入口类。

    构造接收可选 ``Config``，用于注入 SPICE 内核目录（``kernel_dir``）。
    """

    def __init__(self, config: Config | None = None) -> None:
        self._config = config or Config()

    @property
    def config(self) -> Config:
        """当前运行配置。"""
        return self._config

    @mcp_exposed(request_model=MissionArchitectureSearchRequest, long_running=True)
    def mission_architecture_search(
        self, progress_callback: ProgressCallback | None = None, **params
    ) -> MissionArchitectureSearchResponse:
        """Interplanetary MGA chain grid search (tier 1). / 行星际多借力链网格搜索（一档）。

        薄封装 ``algorithm/transfer/mga.search_mga_chains``：先做 Pydantic 校验，
        再展开发射窗口与逐 leg TOF 网格，然后做纯网格搜索（Lambert leg + 无动力
        flyby 等模/近心点剔除 + 日心 Tisserand 诊断），最后把 top-N 翻译为 Response。
        ``progress_callback(fraction, message)`` 上报网格进度（#576）。
        结果不入 catalog（ADR 0054 决策 4）。
        """
        try:
            request = MissionArchitectureSearchRequest(**params)
        except ValidationError as exc:
            raise invalid_params_orbit_error(str(exc)) from exc
        try:
            from .algorithm.transfer import search_mga_chains

            # 仅字符串窗口端点需要 SPICE 解析。纯 JD_TDB 窗口走算术换算，
            # 不加载内核（迟加载星历由算法层缺省路径负责）。
            spice = None
            if any(isinstance(endpoint, str) for endpoint in request.launch_window):
                from e2m2e.algorithm.design.design_orbit import load_design_kernels
                from e2m2e.data.kernels.manager import SPICEManager

                spice = SPICEManager()
                load_design_kernels(spice, self._config.kernel_dir)

            def endpoint_to_et(endpoint: str | float) -> float:
                if isinstance(endpoint, str):
                    if spice is None:  # pragma: no cover - 上面的加载分支已保证
                        raise OrbitError(
                            "INVALID_PARAMS",
                            "字符串历元端点需要 SPICE 时间解析，但未加载内核",
                            status=ConvergenceState.FAILED,
                            cause=FailureCause.INVALID_INPUT,
                        )
                    return float(spice.utc_to_et(endpoint))
                return _jd_tdb_to_et(endpoint)

            window_start = endpoint_to_et(request.launch_window[0])
            window_end = endpoint_to_et(request.launch_window[1])
            if window_end <= window_start:
                raise invalid_params_orbit_error(
                    f"launch_window 的终点须晚于起点，得到 {request.launch_window}"
                )
            launch_epochs = _inclusive_step_grid(
                window_start, window_end, request.launch_window_step_days * SECONDS_PER_DAY
            )
            leg_tof_grids = [
                _inclusive_step_grid(lower, upper, request.leg_tof_step_days)
                for lower, upper in request.leg_tof_ranges
            ]
            total_batches = len(launch_epochs) * len(leg_tof_grids)
            _emit_progress(progress_callback, 0.0, "MGA 链搜索开始")
            result = search_mga_chains(
                request.body_sequence,
                launch_epochs,
                leg_tof_grids,
                request.min_flyby_pericenter_km,
                ephemeris=spice,
                kernel_dir=self._config.kernel_dir,
                v_inf_match_tol_km_s=request.v_inf_match_tol_km_s,
                top_n=request.top_n,
                progress_callback=_mga_search_progress(progress_callback, total_batches),
            )
            response = MissionArchitectureSearchResponse(
                status=result.status,
                cause=result.cause,
                message=result.message,
                candidates=[
                    MgaChainCandidate(
                        launch_epoch_jd_tdb=(
                            _JD_TDB_AT_J2000 + candidate.launch_epoch_et / SECONDS_PER_DAY
                        ),
                        leg_tofs_days=list(candidate.leg_tofs_days),
                        departure_v_inf_km_s=candidate.departure_v_inf_km_s,
                        arrival_v_inf_km_s=candidate.arrival_v_inf_km_s,
                        total_delta_v_km_s=candidate.total_delta_v_km_s,
                        flybys=[
                            MgaFlybyInfo(
                                body=flyby.body,
                                v_inf_km_s=flyby.v_inf_km_s,
                                turn_angle_deg=math.degrees(flyby.turn_angle_rad),
                                pericenter_radius_km=(
                                    None
                                    if math.isinf(flyby.pericenter_radius_km)
                                    else flyby.pericenter_radius_km
                                ),
                                tisserand_before=flyby.tisserand_before,
                                tisserand_after=flyby.tisserand_after,
                            )
                            for flyby in candidate.flybys
                        ],
                    )
                    for candidate in result.candidates
                ],
            )
        except OrbitError:
            raise
        except Exception as exc:
            raise tool_failure_orbit_error(exc, "MISSION_SEARCH_FAILED") from exc
        _emit_progress(progress_callback, 1.0, "MGA 链搜索完成")
        return response

    @mcp_exposed(request_model=LowThrustPreliminaryRequest, long_running=True)
    def low_thrust_preliminary(
        self, progress_callback: ProgressCallback | None = None, **params
    ) -> LowThrustPreliminaryResponse:
        """Low-thrust transfer preliminary design (tier 1). / 低推力转移预设计（一档）。

        薄封装 ``algorithm/transfer/sims_flanagan.SimsFlanaganMultiLegProblem``：
        先做 Pydantic 校验，再求解多 leg 链（rendezvous/flyby 节点）的段中冲量 NLP
        （SLSQP，全解析雅可比），最后把解翻译为 Response。单 leg = 一个 rendezvous 节点。
        ``backend`` 双档（ADR 0050）：``"conic"`` 二体封闭解。``"ephemeris"``
        星历 N 体数值传播（#727，经 ``EphemerisDynamics``/``propagate_with_stm_py``，
        需 epoch/bodies/origin 星历上下文，内核经 ``load_design_kernels`` 加载）。
        结果不入 catalog（ADR 0054 决策 4）。
        """
        try:
            request = LowThrustPreliminaryRequest(**params)
        except ValidationError as exc:
            raise invalid_params_orbit_error(str(exc)) from exc
        try:
            from .algorithm.transfer import (
                SimsFlanaganMultiLegProblem,
                SimsFlanaganNode,
                SimsFlanaganPropulsion,
            )

            propulsion = SimsFlanaganPropulsion(
                isp_s=request.propulsion.isp_s,
                t_max_n=request.propulsion.t_max_n,
                p0_w=request.propulsion.p0_w,
                p_bus_w=request.propulsion.p_bus_w,
                efficiency=request.propulsion.efficiency,
                r_helio_km=request.propulsion.r_helio_km,
            )
            nodes = [
                SimsFlanaganNode(
                    kind=node.kind,
                    state=np.asarray(node.state, dtype=float),
                    mu_km3_s2=node.mu_km3_s2,
                    r_p_min_km=node.r_p_min_km,
                )
                for node in request.nodes
            ]

            epoch_et_s: float | None = None
            ephemeris_system = None
            if request.backend == "ephemeris":
                bodies = request.bodies
                origin = request.origin
                assert bodies is not None and origin is not None  # 模型层已校验在场
                from e2m2e.algorithm.design.design_orbit import load_design_kernels
                from e2m2e.algorithm.dynamics.ephemeris_system import EphemerisSystem
                from e2m2e.algorithm.propagation import epoch_to_et
                from e2m2e.data.kernels.manager import SPICEManager

                # 与 orbit_propagation/propagate_orbit 同惯例：内核加载后不卸载
                # （SPICEManager 对重复加载去重，长任务 worker 子进程内调用时内核
                # 在调用内加载，无跨进程问题）。
                spice = SPICEManager()
                load_design_kernels(spice, self._config.kernel_dir)
                epoch_et_s = epoch_to_et(spice, request.epoch)
                ephemeris_system = EphemerisSystem(bodies=list(bodies), spice=spice, origin=origin)
            _emit_progress(progress_callback, 0.0, "Sims-Flanagan 预设计开始")
            problem = SimsFlanaganMultiLegProblem(
                np.asarray(request.departure_state, dtype=float),
                nodes,
                request.leg_tofs_s,
                propulsion,
                request.initial_mass_kg,
                request.mu_km3_s2,
                backend=request.backend,
                epoch_et_s=epoch_et_s,
                ephemeris_system=ephemeris_system,
            )
            solution = problem.solve(
                request.n_segments,
                cost=request.cost,
                cost_weights=(
                    tuple(request.cost_weights) if request.cost_weights is not None else None
                ),
                tof_bounds_s=request.tof_bounds_s,
                guess=request.guess,
                ftol=request.ftol,
                maxiter=request.maxiter,
                use_analytic_jac=request.use_analytic_jac,
            )
            response = LowThrustPreliminaryResponse(
                status=solution.status,
                cause=solution.cause,
                message=solution.message,
                legs=[
                    LowThrustLegInfo(
                        impulses_km_s=leg.impulses_km_s.tolist(),
                        impulse_times_s=leg.impulse_times_s.tolist(),
                        node_times_s=leg.node_times_s.tolist(),
                        forward_states=leg.forward_states.tolist(),
                        backward_states=leg.backward_states.tolist(),
                        matchpoint_residual=leg.matchpoint_residual.tolist(),
                    )
                    for leg in solution.legs
                ],
                flybys=[
                    LowThrustFlybyInfo(
                        v_inf_in_km_s=fb.v_inf_in_km_s.tolist(),
                        v_inf_out_km_s=fb.v_inf_out_km_s.tolist(),
                        v_inf_km_s=fb.v_inf_km_s,
                        turn_angle_deg=math.degrees(fb.turn_angle_rad),
                        pericenter_radius_km=(
                            None if math.isinf(fb.pericenter_radius_km) else fb.pericenter_radius_km
                        ),
                    )
                    for fb in solution.flybys
                ],
                leg_tofs_s=[float(tof) for tof in solution.leg_tofs_s],
                delta_v_total_km_s=solution.delta_v_total_km_s,
                final_mass_kg=solution.final_mass_kg,
                fuel_kg=solution.fuel_kg,
                objective_value=solution.objective_value,
                cost=solution.cost,
                n_iter=solution.n_iter,
            )
        except OrbitError:
            raise
        except Exception as exc:
            raise tool_failure_orbit_error(exc, "LOW_THRUST_PRELIMINARY_FAILED") from exc
        _emit_progress(progress_callback, 1.0, "Sims-Flanagan 预设计完成")
        return response
