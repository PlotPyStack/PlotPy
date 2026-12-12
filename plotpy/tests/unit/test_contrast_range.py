# -*- coding: utf-8 -*-
#
# Licensed under the terms of the BSD 3-Clause
# (see plotpy/LICENSE for details)

"""Symmetric adjustment of the contrast range with the `Ctrl` key (Issue #104).

Dragging a bound of the range selection of the contrast adjustment panel with the
`Ctrl` key held down moves the other bound symmetrically, so that the center of
the contrast range stays unchanged.

The `Ctrl` key may be pressed or released during the drag (Issue #105): it is then
taken into account at each move of the mouse, and the drag is neither frozen nor
left unfinished. Such a drag is undone and redone exactly, with a single undo or redo.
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

LEFT = QC.Qt.MouseButton.LeftButton
RIGHT = QC.Qt.MouseButton.RightButton
NO_BUTTON = QC.Qt.MouseButton.NoButton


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


def send_mouse(
    histogram: LevelsHistogram,
    evtype: QC.QEvent.Type,
    level: float,
    button: QC.Qt.MouseButton,
    buttons: QC.Qt.MouseButton,
    ctrl: bool,
) -> None:
    """Send a mouse event to the histogram, at the position of a level, with or
    without the `Ctrl` key held down"""
    mod = QC.Qt.KeyboardModifier.NoModifier
    if ctrl:
        mod = QC.Qt.KeyboardModifier.ControlModifier
    canvas = histogram.canvas()
    xmap = histogram.canvasMap(histogram.range.xAxis())
    pos = QC.QPointF(round(xmap.transform(level)), canvas.contentsRect().center().y())
    glob = QC.QPointF(canvas.mapToGlobal(pos.toPoint()))
    event = QG.QMouseEvent(evtype, pos, glob, button, buttons, mod)
    QW.QApplication.sendEvent(canvas, event)


def press(histogram: LevelsHistogram, level: float, ctrl: bool = False) -> None:
    """Press the left mouse button on the histogram at a level"""
    send_mouse(histogram, QC.QEvent.Type.MouseButtonPress, level, LEFT, LEFT, ctrl)


def move(histogram: LevelsHistogram, level: float, ctrl: bool = False) -> None:
    """Move the mouse on the histogram to a level, the left button held down"""
    send_mouse(histogram, QC.QEvent.Type.MouseMove, level, NO_BUTTON, LEFT, ctrl)


def hover(histogram: LevelsHistogram, level: float, ctrl: bool = False) -> None:
    """Move the mouse on the histogram to a level, no button held down"""
    send_mouse(histogram, QC.QEvent.Type.MouseMove, level, NO_BUTTON, NO_BUTTON, ctrl)


def release(histogram: LevelsHistogram, level: float, ctrl: bool = False) -> None:
    """Release the left mouse button on the histogram at a level"""
    evtype = QC.QEvent.Type.MouseButtonRelease
    send_mouse(histogram, evtype, level, LEFT, NO_BUTTON, ctrl)


def drag(
    histogram: LevelsHistogram,
    levels: Sequence[float],
    ctrl: bool | Sequence[bool],
    release_ctrl: bool | None = None,
) -> None:
    """Press the left mouse button on the histogram at the first level, move the
    mouse through the next levels and release the button at the last level

    The `Ctrl` key is held down during the whole drag (`ctrl` is a boolean) or at
    some levels only (`ctrl` has one flag per level). The button is released with
    the `Ctrl` state of the last level, unless `release_ctrl` gives another one."""
    flags = [ctrl] * len(levels) if isinstance(ctrl, bool) else list(ctrl)
    assert len(flags) == len(levels)
    press(histogram, levels[0], flags[0])
    for level, flag in zip(levels[1:], flags[1:]):
        move(histogram, level, flag)
    release(histogram, levels[-1], flags[-1] if release_ctrl is None else release_ctrl)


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


def test_ctrl_pressed_during_drag(contrast: tuple[LevelsHistogram, ImageItem]) -> None:
    """Pressing `Ctrl` during the drag of a bound does not freeze the drag: the other
    bound then follows symmetrically, around the current center of the range"""
    histogram, image = contrast
    drag(histogram, (20.0, 15.0, 10.0), ctrl=(False, False, True))
    check_range(histogram, image, (10.0, 85.0))


def test_ctrl_released_during_drag(contrast: tuple[LevelsHistogram, ImageItem]) -> None:
    """Releasing `Ctrl` during the drag of a bound does not freeze the drag: the
    other bound then stays where it is"""
    histogram, image = contrast
    drag(histogram, (20.0, 10.0, 5.0), ctrl=(True, True, False))
    check_range(histogram, image, (5.0, 90.0))


def test_ctrl_toggled_repeatedly_during_drag(
    contrast: tuple[LevelsHistogram, ImageItem],
) -> None:
    """`Ctrl` is taken into account at each move of the mouse when it is pressed and
    released repeatedly during a drag: each move applies to the current range"""
    histogram, image = contrast
    steps = [
        (18.0, False, (18.0, 80.0)),
        (15.0, True, (15.0, 83.0)),
        (12.0, True, (12.0, 86.0)),
        (10.0, False, (10.0, 86.0)),
        (8.0, False, (8.0, 86.0)),
        (6.0, True, (6.0, 88.0)),
        (5.0, True, (5.0, 89.0)),
    ]
    press(histogram, 20.0)
    for level, ctrl, expected in steps:
        move(histogram, level, ctrl)
        check_range(histogram, image, expected)
    release(histogram, 5.0, ctrl=True)
    check_range(histogram, image, steps[-1][2])


@pytest.mark.parametrize("ctrl", [False, True], ids=["without Ctrl", "with Ctrl"])
def test_release_after_ctrl_changed_ends_drag(
    contrast: tuple[LevelsHistogram, ImageItem], ctrl: bool
) -> None:
    """Releasing the mouse button after `Ctrl` was pressed or released ends the drag:
    the bound does not follow the mouse any more, and a new drag can start"""
    histogram, image = contrast
    drag(histogram, (20.0, 15.0), ctrl=ctrl, release_ctrl=not ctrl)
    expected = (15.0, 85.0) if ctrl else (15.0, 80.0)
    check_range(histogram, image, expected)
    hover(histogram, 5.0, ctrl=ctrl)
    check_range(histogram, image, expected)
    drag(histogram, (15.0, 12.0), ctrl=False)
    check_range(histogram, image, (12.0, expected[1]))


def test_other_button_ignored_during_drag(
    contrast: tuple[LevelsHistogram, ImageItem],
) -> None:
    """Pressing and releasing another mouse button during a drag has no effect: the
    drag goes on and ends with the release of the button which started it"""
    histogram, image = contrast
    press(histogram, 20.0)
    evtype = QC.QEvent.Type.MouseButtonPress
    send_mouse(histogram, evtype, 20.0, RIGHT, LEFT | RIGHT, ctrl=False)
    evtype = QC.QEvent.Type.MouseButtonRelease
    send_mouse(histogram, evtype, 20.0, RIGHT, LEFT, ctrl=False)
    move(histogram, 10.0)
    check_range(histogram, image, (10.0, 80.0))
    release(histogram, 10.0)
    hover(histogram, 5.0)
    check_range(histogram, image, (10.0, 80.0))


@pytest.mark.parametrize(
    "levels, ctrl",
    [
        ((20.0, 15.0, 10.0), (False, False, True)),
        ((20.0, 10.0, 5.0), (True, True, False)),
        ((20.0, 18.0, 15.0, 12.0, 10.0), (False, True, False, True, False)),
        ((20.0, 30.0, 60.0), (False, False, True)),
    ],
    ids=["Ctrl pressed", "Ctrl released", "Ctrl toggled", "last move refused"],
)
def test_undo_redo_after_ctrl_changed_during_drag(
    contrast: tuple[LevelsHistogram, ImageItem],
    levels: tuple[float, ...],
    ctrl: tuple[bool, ...],
) -> None:
    """Undoing or redoing a drag during which `Ctrl` was pressed or released restores
    the exact range before or after the drag, with a single undo or redo, whatever
    the last move of the drag: moving the bound again could not restore it"""
    histogram, image = contrast
    before = histogram.range.get_range()
    drag(histogram, levels, ctrl=ctrl)
    after = histogram.range.get_range()
    assert after != before
    press_ctrl_key(histogram, QC.Qt.Key.Key_Z)
    assert histogram.range.get_range() == before
    assert image.get_lut_range() == pytest.approx(before)
    press_ctrl_key(histogram, QC.Qt.Key.Key_Y)
    assert histogram.range.get_range() == after
    assert image.get_lut_range() == pytest.approx(after)
