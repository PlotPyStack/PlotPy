# -*- coding: utf-8 -*-
#
# Licensed under the terms of the BSD 3-Clause
# (see plotpy/LICENSE for details)

"""Symmetric adjustment of the contrast range with the `Ctrl` key (Issue #104).

Dragging a bound of the range selection of the contrast adjustment panel with the
`Ctrl` key held down moves the other bound symmetrically, so that the center of
the contrast range stays unchanged.
"""

from __future__ import annotations

from collections.abc import Generator, Sequence

import numpy as np
import pytest
from guidata.qthelpers import qt_app_context
from qtpy import QtCore as QC
from qtpy import QtGui as QG
from qtpy import QtWidgets as QW

from plotpy.builder import make
from plotpy.items import ImageItem
from plotpy.panels.contrastadjustment import LevelsHistogram

#: Tolerance on the levels reached by the mouse, which moves by whole pixels
PIXEL_TOL = 1.0


@pytest.fixture(name="contrast")
def fixture_contrast() -> Generator[tuple[LevelsHistogram, ImageItem], None, None]:
    """Yield the levels histogram of a dialog showing an image, and the image,
    with a histogram X axis ranging from 0 to 100 and a contrast range [20, 80]"""
    with qt_app_context(exec_loop=False):
        win = make.dialog(type="image", show_contrast=True)
        plot = win.manager.get_plot()
        image = make.image(np.arange(10000.0).reshape(100, 100))
        plot.add_item(image)
        plot.set_active_item(image)
        histogram = win.manager.get_contrast_panel().histogram
        win.show()
        QW.QApplication.processEvents()
        histogram.set_axis_limits("bottom", 0.0, 100.0)
        histogram.replot()
        histogram.set_range(20.0, 80.0)
        yield histogram, image
        win.close()


def drag(histogram: LevelsHistogram, levels: Sequence[float], ctrl: bool) -> None:
    """Press the left mouse button on the histogram at the first level, move the
    mouse through the next levels and release the button at the last level"""
    mod = QC.Qt.KeyboardModifier.NoModifier
    if ctrl:
        mod = QC.Qt.KeyboardModifier.ControlModifier
    left, nobtn = QC.Qt.MouseButton.LeftButton, QC.Qt.MouseButton.NoButton
    canvas = histogram.canvas()
    xmap = histogram.canvasMap(histogram.range.xAxis())
    y = canvas.contentsRect().center().y()
    events = [(QC.QEvent.Type.MouseButtonPress, levels[0], left, left)]
    events += [(QC.QEvent.Type.MouseMove, lvl, nobtn, left) for lvl in levels[1:]]
    events += [(QC.QEvent.Type.MouseButtonRelease, levels[-1], left, nobtn)]
    for evtype, level, button, buttons in events:
        pos = QC.QPointF(round(xmap.transform(level)), y)
        glob = QC.QPointF(canvas.mapToGlobal(pos.toPoint()))
        event = QG.QMouseEvent(evtype, pos, glob, button, buttons, mod)
        QW.QApplication.sendEvent(canvas, event)


def press_ctrl_key(histogram: LevelsHistogram, key: QC.Qt.Key) -> None:
    """Press a key with the `Ctrl` key held down on the histogram"""
    mod = QC.Qt.KeyboardModifier.ControlModifier
    event = QG.QKeyEvent(QC.QEvent.Type.KeyPress, key, mod)
    QW.QApplication.sendEvent(histogram.canvas(), event)


def check_range(
    histogram: LevelsHistogram, image: ImageItem, expected: tuple[float, float]
) -> None:
    """Check the contrast range of the histogram and the LUT range of the image"""
    assert histogram.range.get_range() == pytest.approx(expected, abs=PIXEL_TOL)
    assert image.get_lut_range() == pytest.approx(histogram.range.get_range())


@pytest.mark.parametrize(
    "levels, expected",
    [((20.0, 10.0), (10.0, 90.0)), ((80.0, 65.0), (35.0, 65.0))],
    ids=["lower bound", "upper bound"],
)
def test_ctrl_drag_keeps_center(
    contrast: tuple[LevelsHistogram, ImageItem],
    levels: tuple[float, float],
    expected: tuple[float, float],
) -> None:
    """Dragging a bound with `Ctrl` moves the other bound symmetrically"""
    histogram, image = contrast
    drag(histogram, levels, ctrl=True)
    check_range(histogram, image, expected)
    assert sum(image.get_lut_range()) / 2 == pytest.approx(50.0)


@pytest.mark.parametrize(
    "levels, ctrl, expected",
    [((20.0, 10.0), False, (10.0, 80.0)), ((50.0, 60.0), True, (30.0, 90.0))],
    ids=["bound without Ctrl", "middle handle with Ctrl"],
)
def test_other_drags_unchanged(
    contrast: tuple[LevelsHistogram, ImageItem],
    levels: tuple[float, float],
    ctrl: bool,
    expected: tuple[float, float],
) -> None:
    """Dragging a bound without `Ctrl` moves this bound only, and dragging the
    middle handle moves the whole range, with or without `Ctrl`"""
    histogram, image = contrast
    drag(histogram, levels, ctrl=ctrl)
    check_range(histogram, image, expected)


@pytest.mark.parametrize(
    "levels, expected",
    [((20.0, 95.0), (20.0, 80.0)), ((20.0, 30.0, 60.0), (30.0, 70.0))],
    ids=["beyond the other bound", "beyond the center after a valid move"],
)
def test_ctrl_drag_beyond_center_refused(
    contrast: tuple[LevelsHistogram, ImageItem],
    levels: tuple[float, ...],
    expected: tuple[float, float],
) -> None:
    """A `Ctrl` drag of a bound beyond the center keeps the last valid range,
    instead of inverting it"""
    histogram, image = contrast
    drag(histogram, levels, ctrl=True)
    check_range(histogram, image, expected)


@pytest.mark.parametrize(
    "levels, expected",
    [((30.0, 35.0), (5.0, 35.0)), ((30.0, 45.0), (10.0, 30.0))],
    ids=["positive bounds", "non-positive bound refused"],
)
def test_ctrl_drag_with_zaxis_log_scale(
    contrast: tuple[LevelsHistogram, ImageItem],
    levels: tuple[float, float],
    expected: tuple[float, float],
) -> None:
    """With a Z-axis logarithmic scale, a `Ctrl` drag making a bound lower than or
    equal to zero is refused, as the LUT range would be clipped to positive values,
    moving the center of the range"""
    histogram, image = contrast
    image.set_zaxis_log_state(True)
    histogram.set_range(10.0, 30.0)
    drag(histogram, levels, ctrl=True)
    check_range(histogram, image, expected)


def test_ctrl_drag_undo_redo(contrast: tuple[LevelsHistogram, ImageItem]) -> None:
    """A `Ctrl` drag can be undone and redone"""
    histogram, image = contrast
    drag(histogram, (20.0, 10.0), ctrl=True)
    check_range(histogram, image, (10.0, 90.0))
    press_ctrl_key(histogram, QC.Qt.Key.Key_Z)
    check_range(histogram, image, (20.0, 80.0))
    press_ctrl_key(histogram, QC.Qt.Key.Key_Y)
    check_range(histogram, image, (10.0, 90.0))
