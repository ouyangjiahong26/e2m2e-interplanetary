"""pytest 配置与共享 fixture：SPICE 内核、星历系统与参考历元。"""

from __future__ import annotations

import os

import pytest
from kernel_helpers import SPICE_KERNEL_DIR


@pytest.fixture
def spice_kernel_path():
    """返回 SPICE 星历内核路径，不存在则跳过。"""
    for name in ("de440.bsp", "de440s.bsp", "de438.bsp", "de435.bsp"):
        kernel_file = os.path.join(SPICE_KERNEL_DIR, name)
        if os.path.exists(kernel_file):
            return kernel_file
    pytest.skip("DE440/DE438/DE435 SPICE kernel not found, set SPICE_KERNEL_DIR")


@pytest.fixture
def reference_epoch():
    """参考历元：2025-06-21 11:00:06 UTC。"""
    return "2025-06-21T11:00:06"


@pytest.fixture
def spice_manager(spice_kernel_path):
    """加载星历内核的 SPICEManager，测试结束后自动卸载。"""
    from e2m2e.data.kernels.manager import SPICEManager

    mgr = SPICEManager()
    mgr.load_kernel(spice_kernel_path)
    yield mgr
    mgr.unload_kernel(spice_kernel_path)


@pytest.fixture
def reference_et(spice_manager, reference_epoch):
    """参考历元 ET。"""
    return spice_manager.utc_to_et(reference_epoch)


@pytest.fixture
def spice_eph_system(spice_manager):
    """J2000 下的地月日星历系统，原点在地球。"""
    from e2m2e.algorithm.dynamics.ephemeris_system import EphemerisSystem
    from e2m2e.data.templates.enums import ReferenceFrame

    return EphemerisSystem(
        bodies=["EARTH", "MOON", "SUN"],
        spice=spice_manager,
        origin="EARTH",
        frame=ReferenceFrame.J2000,
    )


@pytest.fixture
def spice_eph_dynamics(spice_eph_system):
    """放宽 rtol/atol/max_step 的星历 N 体动力学，加速测试。"""
    from e2m2e.algorithm.dynamics.ephemeris_dynamics import EphemerisDynamics

    d = EphemerisDynamics(system=spice_eph_system)
    d.rtol = 1e-10
    d.atol = 1e-10
    d.max_step = 600.0
    return d
