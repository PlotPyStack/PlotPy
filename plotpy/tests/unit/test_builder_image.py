# -*- coding: utf-8 -*-
#
# Licensed under the terms of the BSD 3-Clause
# (see plotpy/LICENSE for details)

"""Test PlotBuilder image factory methods"""

import numpy as np
import pytest
from guidata.qthelpers import qt_app_context

from plotpy.builder import make
from plotpy.constants import LUTAlpha
from plotpy.tests.unit.test_builder_curve import show_items_qtbot


def _make_image(
    alpha_function=None,
    xdata=[None, None],
    ydata=[None, None],
    pixel_size=None,
    center_on=None,
    interpolation="linear",
    background_color=None,
    eliminate_outliers=None,
    lut_range=None,
    lock_position=None,
):
    """Make image"""
    data = np.ones((50, 50), dtype=np.uint16)
    return make.image(
        data,
        title="Title",
        alpha_function=alpha_function,
        alpha=0.5,
        background_color=background_color,
        colormap="jet",
        xdata=xdata,
        ydata=ydata,
        pixel_size=pixel_size,
        center_on=center_on,
        interpolation=interpolation,
        eliminate_outliers=eliminate_outliers,
        xformat="%.1f",
        yformat="%.1f",
        zformat="%.1f",
        lut_range=lut_range,
        lock_position=lock_position,
    )


@pytest.mark.parametrize(
    "alpha_function",
    [
        None,
        LUTAlpha.NONE,
        LUTAlpha.CONSTANT,
        LUTAlpha.LINEAR,
        LUTAlpha.SIGMOID,
        LUTAlpha.TANH,
        LUTAlpha.STEP,
    ],
)
def test_builder_image_alpha_function(alpha_function):
    with qt_app_context(exec_loop=False):
        item = _make_image(alpha_function=alpha_function)
        show_items_qtbot([item])


@pytest.mark.parametrize(
    "xdata,ydata", [[[None, None], [None, None]], [[-10, 10], [-10, 10]]]
)
def test_builder_image_xdata_ydata(xdata, ydata):
    with qt_app_context(exec_loop=False):
        item = _make_image(xdata=xdata, ydata=ydata)
        show_items_qtbot([item])


@pytest.mark.parametrize("pixel_size", [None, 1.0, (1.0, 2.0)])
def test_builder_image_pixel_size(pixel_size):
    with qt_app_context(exec_loop=False):
        item = _make_image(pixel_size=pixel_size)
        show_items_qtbot([item])


@pytest.mark.parametrize("center_on", [None, [1.0, 3.0]])
def test_builder_image_center_on(center_on):
    with qt_app_context(exec_loop=False):
        item = _make_image(center_on=center_on, pixel_size=(1.0, 1.0))
        show_items_qtbot([item])


@pytest.mark.parametrize("interpolation", ["nearest", "linear", "antialiasing"])
def test_builder_image_interpolation(interpolation):
    with qt_app_context(exec_loop=False):
        item = _make_image(interpolation=interpolation)
        show_items_qtbot([item])


@pytest.mark.parametrize("background_color", [None, "red"])
def test_builder_image_background_color(background_color):
    with qt_app_context(exec_loop=False):
        item = _make_image(background_color=background_color)
        show_items_qtbot([item])


@pytest.mark.parametrize("eliminate_outliers", [None, 3.0])
def test_builder_image_eliminate_outliers(eliminate_outliers):
    with qt_app_context(exec_loop=False):
        item = _make_image(eliminate_outliers=eliminate_outliers)
        show_items_qtbot([item])


def _make_data_with_non_finite_values() -> np.ndarray:
    """Make data ranging from 0 to 1, with infinite and NaN values"""
    data = np.linspace(0.0, 1.0, 50 * 50).reshape(50, 50)
    data[25, :3] = np.inf, -np.inf, np.nan
    return data


@pytest.mark.parametrize("eliminate_outliers", [None, 0.1])
def test_builder_image_infinite_values(eliminate_outliers):
    """Infinite values are ignored by the automatic LUT range"""
    data = _make_data_with_non_finite_values()
    x = y = np.arange(50.0)
    with qt_app_context(exec_loop=False):
        items = [
            make.image(data, eliminate_outliers=eliminate_outliers),
            make.maskedxyimage(x, y, data, eliminate_outliers=eliminate_outliers),
        ]
        for item in items:
            vmin, vmax = item.get_lut_range()
            if eliminate_outliers is None:
                assert (vmin, vmax) == (0.0, 1.0)
            else:
                assert 0.0 <= vmin < vmax <= 1.0
        show_items_qtbot(items)


def test_image_set_data_infinite_values():
    """Infinite values are ignored by the LUT range when setting data"""
    data = _make_data_with_non_finite_values()
    with qt_app_context(exec_loop=False):
        item = make.image(np.ones_like(data))
        item.set_data(data)
        assert item.get_lut_range() == (0.0, 1.0)
        item.set_zaxis_log_state(True)
        item.set_data(data)
        vmin, vmax = item.get_lut_range()
        assert 0.0 < vmin < vmax == 1.0
        item.set_zaxis_log_state(False)
        assert item.get_lut_range() == (0.0, 1.0)
        show_items_qtbot([item])


@pytest.mark.parametrize("lut_range", [None, [0.0, 100.0]])
def test_builder_image_lut_range(lut_range):
    with qt_app_context(exec_loop=False):
        item = _make_image(lut_range=lut_range)
        show_items_qtbot([item])


@pytest.mark.parametrize("lock_position", [None, True, False])
def test_builder_image_lock_position(lock_position):
    with qt_app_context(exec_loop=False):
        item = _make_image(lock_position=lock_position)
        show_items_qtbot([item])
