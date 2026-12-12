# -*- coding: utf-8 -*-
#
# Licensed under the terms of the BSD 3-Clause
# (see plotpy/LICENSE for details)

"""Unit tests for ``plotpy.mathutils.arrayfuncs``."""

from __future__ import annotations

import numpy as np

from plotpy.mathutils import arrayfuncs


def test_get_nan_min_max_empty_float() -> None:
    """Empty float arrays must not raise and should return NaN."""
    empty = np.array([], dtype=np.float64)
    assert np.isnan(arrayfuncs.get_nan_min(empty))
    assert np.isnan(arrayfuncs.get_nan_max(empty))
    rng = arrayfuncs.get_nan_range(empty)
    assert np.isnan(rng[0]) and np.isnan(rng[1])


def test_get_nan_min_max_empty_integer() -> None:
    """Empty integer arrays must not raise and should return NaN."""
    empty = np.array([], dtype=np.int32)
    assert np.isnan(arrayfuncs.get_nan_min(empty))
    assert np.isnan(arrayfuncs.get_nan_max(empty))


def test_get_nan_min_max_all_nan() -> None:
    """All-NaN float arrays must not raise and should return NaN."""
    data = np.array([np.nan, np.nan, np.nan], dtype=np.float64)
    assert np.isnan(arrayfuncs.get_nan_min(data))
    assert np.isnan(arrayfuncs.get_nan_max(data))


def test_get_nan_min_max_regular() -> None:
    """Regression test: regular arrays still work."""
    data = np.array([3.0, 1.0, np.nan, 4.0, 2.0])
    assert arrayfuncs.get_nan_min(data) == 1.0
    assert arrayfuncs.get_nan_max(data) == 4.0


def test_get_finite_range() -> None:
    """Infinite values are ignored, like NaNs."""
    data = np.array([3.0, np.inf, 1.0, np.nan, -np.inf, 4.0])
    assert arrayfuncs.get_finite_range(data) == (1.0, 4.0)
    assert arrayfuncs.get_finite_range(data[:4]) == (1.0, 3.0)
    # Like get_nan_range, the mask of a masked array is ignored
    masked = np.ma.array(data, mask=[0, 0, 1, 0, 0, 0])
    assert arrayfuncs.get_finite_range(masked) == (1.0, 4.0)
    assert arrayfuncs.get_finite_range(np.array([5, 2, 7])) == (2, 7)
    for data in (np.array([np.inf, np.nan, -np.inf]), np.array([], dtype=float)):
        rng = arrayfuncs.get_finite_range(data)
        assert np.isnan(rng[0]) and np.isnan(rng[1])


if __name__ == "__main__":
    test_get_nan_min_max_empty_float()
    test_get_nan_min_max_empty_integer()
    test_get_nan_min_max_all_nan()
    test_get_nan_min_max_regular()
    test_get_finite_range()
