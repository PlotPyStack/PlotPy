# -*- coding: utf-8 -*-

"""
Array functions
---------------

Overview
^^^^^^^^

The :py:mod:`.arrayfuncs` module provides miscellaneous array functions.

The following functions are available:

* :py:func:`.get_nan_min`
* :py:func:`.get_nan_max`
* :py:func:`.get_nan_range`
* :py:func:`.get_finite_range`

Reference
^^^^^^^^^

.. autofunction:: get_nan_min
.. autofunction:: get_nan_max
.. autofunction:: get_nan_range
.. autofunction:: get_finite_range
"""

from __future__ import annotations

import warnings

import numpy as np


def get_nan_min(data: np.ndarray | np.ma.MaskedArray) -> float:
    """Return minimum value of data, ignoring NaNs

    Args:
        data: Data array (or masked array)

    Returns:
        float: Minimum value of data, ignoring NaNs (NaN if data is empty
         or contains only NaNs)
    """
    if isinstance(data, np.ma.MaskedArray):
        data = data.data
    if data.size == 0:
        return float("nan")
    if data.dtype.name in ("float32", "float64", "float128"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            return np.nanmin(data)
    else:
        return data.min()


def get_nan_max(data: np.ndarray | np.ma.MaskedArray) -> float:
    """Return maximum value of data, ignoring NaNs

    Args:
        data: Data array (or masked array)

    Returns:
        float: Maximum value of data, ignoring NaNs (NaN if data is empty
         or contains only NaNs)
    """
    if isinstance(data, np.ma.MaskedArray):
        data = data.data
    if data.size == 0:
        return float("nan")
    if data.dtype.name in ("float32", "float64", "float128"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            return np.nanmax(data)
    else:
        return data.max()


def get_nan_range(data: np.ndarray | np.ma.MaskedArray) -> tuple[float, float]:
    """Return range of data, i.e. (min, max), ignoring NaNs

    Args:
        data: Data array (or masked array)

    Returns:
        tuple: Minimum and maximum value of data, ignoring NaNs
    """
    return get_nan_min(data), get_nan_max(data)


def get_finite_range(data: np.ndarray | np.ma.MaskedArray) -> tuple[float, float]:
    """Return range of data, i.e. (min, max), ignoring NaNs and infinite values

    Args:
        data: Data array (or masked array)

    Returns:
        tuple: Minimum and maximum finite value of data (NaN if data is empty
         or contains no finite value)
    """
    vmin, vmax = get_nan_range(data)
    if np.isinf(vmin) or np.isinf(vmax):
        if isinstance(data, np.ma.MaskedArray):
            data = data.data
        finite = data[np.isfinite(data)]
        if finite.size == 0:
            return float("nan"), float("nan")
        vmin, vmax = finite.min(), finite.max()
    return vmin, vmax
