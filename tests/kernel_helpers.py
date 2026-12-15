"""测试用的 SPICE 内核与原生符号检查辅助模块。"""

import importlib
import os
import sys

import pytest

SPICE_KERNEL_DIR = os.environ.get("SPICE_KERNEL_DIR", "kernels")


def spice_kernels_available() -> bool:
    """SPICE 内核（闰秒 .tls 与星历 .bsp）是否齐备。"""
    if not os.path.isdir(SPICE_KERNEL_DIR):
        return False
    names = os.listdir(SPICE_KERNEL_DIR)
    has_tls = any(f.endswith(".tls") for f in names)
    has_bsp = any(f.endswith(".bsp") for f in names)
    return has_tls and has_bsp


requires_spice = pytest.mark.skipif(
    not spice_kernels_available(),
    reason="SPICE kernels (.tls + .bsp) not available; set SPICE_KERNEL_DIR",
)


def native_symbols_available(*symbols: str) -> bool:
    """e2m2e._integrators 可导入且指定符号在 e2m2e.integrators 非 None。"""
    module = sys.modules.get("e2m2e.integrators")
    if module is None:
        try:
            module = importlib.import_module("e2m2e.integrators")
        except ImportError:
            return False
    return all(getattr(module, symbol, None) is not None for symbol in symbols)


def requires_native_symbols(*symbols: str):
    """原生符号缺失时跳过并提示重建 e2m2e 扩展。"""
    return pytest.mark.skipif(
        not native_symbols_available(*symbols),
        reason=(
            "e2m2e._integrators 缺少所需符号："
            + ", ".join(symbols)
            + "。CSPICE 是扩展的必选依赖。请在 e2m2e 中运行 make dev 重建扩展"
        ),
    )
