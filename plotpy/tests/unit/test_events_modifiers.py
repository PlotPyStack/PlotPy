# -*- coding: utf-8 -*-
#
# Licensed under the terms of the BSD 3-Clause
# (see plotpy/LICENSE for details)

"""Keyboard modifiers during the drags of the selection tool (Issue #105).

The modifier keys held down when the mouse button is pressed tell which handler of the
selection tool starts the drag (e.g. `Ctrl` for the multiple selection). Once started,
the drag goes on and ends whatever the modifier keys pressed or released in the
meantime, instead of being frozen or left unfinished.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from typing import TYPE_CHECKING

import numpy as np
import pytest
import qtpy.QtCore as QC
import qtpy.QtGui as QG
import qtpy.QtWidgets as QW
from guidata.qthelpers import qt_app_context

from plotpy.builder import make
from plotpy.constants import X_BOTTOM, Y_LEFT
from plotpy.events import MouseEventMatch, MouseMoveMatch, StatefulEventFilter
from plotpy.tests.unit.utils import create_window
from plotpy.tools import SelectTool

if TYPE_CHECKING:
    from qwt import QwtPlotItem

    from plotpy.plot.base import BasePlot

LEFT = QC.Qt.MouseButton.LeftButton
RIGHT = QC.Qt.MouseButton.RightButton
NO_BUTTON = QC.Qt.MouseButton.NoButton

NO_MOD = QC.Qt.KeyboardModifier.NoModifier
CTRL = QC.Qt.KeyboardModifier.ControlModifier
SHIFT = QC.Qt.KeyboardModifier.ShiftModifier
ALT = QC.Qt.KeyboardModifier.AltModifier

PRESS = QC.QEvent.Type.MouseButtonPress
MOVE = QC.QEvent.Type.MouseMove
RELEASE = QC.QEvent.Type.MouseButtonRelease

#: Tolerance (data units) on the positions reached by the mouse, which moves by whole
#: pixels
TOL = 0.5


def new_event(
    kind: QC.QEvent.Type,
    button: QC.Qt.MouseButton,
    buttons: QC.Qt.MouseButton,
    mods: QC.Qt.KeyboardModifier,
) -> QG.QMouseEvent:
    """Create a mouse event"""
    pos = QC.QPointF(10.0, 10.0)
    return QG.QMouseEvent(kind, pos, pos, button, buttons, mods)


@pytest.mark.parametrize(
    "mods",
    [NO_MOD, CTRL, SHIFT, CTRL | SHIFT, ALT],
    ids=["no modifier", "Ctrl", "Shift", "Ctrl+Shift", "Alt"],
)
def test_matchers_ignoring_modifiers(mods: QC.Qt.KeyboardModifier) -> None:
    """A matcher created with `None` as keyboard modifiers matches the events of its
    type and button, whatever the modifier keys"""
    press = MouseEventMatch(PRESS, LEFT, None)
    release = MouseEventMatch(RELEASE, LEFT, None)
    move = MouseMoveMatch(MOVE, LEFT, None)
    assert press(new_event(PRESS, LEFT, LEFT, mods))
    assert release(new_event(RELEASE, LEFT, NO_BUTTON, mods))
    assert move(new_event(MOVE, NO_BUTTON, LEFT, mods))
    # Moves with no button held down (hovering) match, as they always did
    assert move(new_event(MOVE, NO_BUTTON, NO_BUTTON, mods))
    # Other buttons and other types of event do not match
    assert not press(new_event(PRESS, RIGHT, RIGHT, mods))
    assert not press(new_event(RELEASE, LEFT, NO_BUTTON, mods))
    assert not release(new_event(RELEASE, RIGHT, NO_BUTTON, mods))
    assert not release(new_event(PRESS, LEFT, LEFT, mods))
    assert not move(new_event(MOVE, NO_BUTTON, RIGHT, mods))
    assert not move(new_event(PRESS, LEFT, LEFT, mods))


def test_matchers_of_modifiers_unchanged() -> None:
    """Matching keyboard modifiers works as before: no modifier at all, or at least
    the given modifiers"""
    no_mod = MouseEventMatch(PRESS, LEFT)
    ctrl = MouseEventMatch(PRESS, LEFT, CTRL)
    assert no_mod(new_event(PRESS, LEFT, LEFT, NO_MOD))
    assert not no_mod(new_event(PRESS, LEFT, LEFT, CTRL))
    assert not no_mod(new_event(PRESS, LEFT, LEFT, SHIFT))
    assert ctrl(new_event(PRESS, LEFT, LEFT, CTRL))
    assert ctrl(new_event(PRESS, LEFT, LEFT, CTRL | SHIFT))
    assert not ctrl(new_event(PRESS, LEFT, LEFT, NO_MOD))
    assert not ctrl(new_event(PRESS, LEFT, LEFT, SHIFT))


def test_filter_keeps_matchers_ignoring_modifiers_apart() -> None:
    """The event filter does not mix up the matchers ignoring the keyboard modifiers
    with the matchers of no modifier, which it keeps in a cache"""
    flt = StatefulEventFilter(None)
    for create in (flt.mouse_move, flt.mouse_release):
        ignoring = create(LEFT, None)
        assert ignoring.modifiers is None
        assert create(LEFT, None) is ignoring
        assert create(LEFT) is not ignoring
    assert "any" in repr(flt.mouse_release(LEFT, None))


class Mouse:
    """Simulate the left mouse button on the canvas of a plot, with positions in data
    coordinates"""

    def __init__(self, plot: BasePlot) -> None:
        self.plot = plot
        self.idle_state = plot.filter.state

    @property
    def idle(self) -> bool:
        """True if the event filter waits for a new action of the selection tool"""
        return self.plot.filter.state == self.idle_state

    def send(
        self,
        kind: QC.QEvent.Type,
        xy: tuple[float, float],
        button: QC.Qt.MouseButton,
        buttons: QC.Qt.MouseButton,
        mods: QC.Qt.KeyboardModifier,
    ) -> None:
        """Send a mouse event to the canvas"""
        canvas = self.plot.canvas()
        pos = QC.QPointF(
            self.plot.transform(X_BOTTOM, xy[0]), self.plot.transform(Y_LEFT, xy[1])
        )
        glob = QC.QPointF(canvas.mapToGlobal(pos.toPoint()))
        event = QG.QMouseEvent(kind, pos, glob, button, buttons, mods)
        QW.QApplication.sendEvent(canvas, event)

    def press(self, xy: tuple[float, float], mods=NO_MOD) -> None:
        """Press the left button"""
        self.send(PRESS, xy, LEFT, LEFT, mods)

    def move(self, xy: tuple[float, float], mods=NO_MOD) -> None:
        """Move the mouse, the left button held down"""
        self.send(MOVE, xy, NO_BUTTON, LEFT, mods)

    def hover(self, xy: tuple[float, float], mods=NO_MOD) -> None:
        """Move the mouse, no button held down"""
        self.send(MOVE, xy, NO_BUTTON, NO_BUTTON, mods)

    def release(self, xy: tuple[float, float], mods=NO_MOD) -> None:
        """Release the left button"""
        self.send(RELEASE, xy, LEFT, NO_BUTTON, mods)


@pytest.fixture(name="selection_plot")
def fixture_selection_plot() -> Generator[Callable[..., Mouse], None, None]:
    """Yield a function which shows items in a window with the selection tool
    activated, and returns the mouse simulator of its plot (-40 to 40 on both axes)"""
    windows = []
    with qt_app_context(exec_loop=False):

        def create(*items: QwtPlotItem) -> Mouse:
            win, _tool = create_window(SelectTool, None, None, list(items))
            windows.append(win)
            win.show()
            plot = win.manager.get_plot()
            plot.set_axis_limits("bottom", -40.0, 40.0)
            plot.set_axis_limits("left", -40.0, 40.0)
            plot.replot()
            QW.QApplication.processEvents()
            return Mouse(plot)

        yield create
        for win in windows:
            win.close()


def test_circle_ctrl_pressed_during_drag(selection_plot: Callable[..., Mouse]) -> None:
    """Pressing `Ctrl` during the drag of a handle of a circle does not freeze the
    drag: the handle goes on following the mouse, and the circle is resized around
    its current center"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    mouse.press((10.0, 0.0))
    mouse.move((14.0, 0.0))
    center = circle.get_center()
    mouse.move((18.0, 0.0), CTRL)
    assert tuple(circle.points[1]) == pytest.approx((18.0, 0.0), abs=TOL)
    assert circle.get_center() == pytest.approx(center, abs=1e-6)
    mouse.release((18.0, 0.0), CTRL)
    assert mouse.idle


def test_circle_ctrl_released_during_drag(selection_plot: Callable[..., Mouse]) -> None:
    """Releasing `Ctrl` during a drag started with `Ctrl` does not freeze the drag:
    the handle goes on following the mouse, the opposite end of the diameter staying
    where it is"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    mouse.press((10.0, 0.0), CTRL)
    mouse.move((14.0, 0.0), CTRL)
    opposite = tuple(circle.points[0])
    mouse.move((18.0, 0.0))
    assert tuple(circle.points[1]) == pytest.approx((18.0, 0.0), abs=TOL)
    assert tuple(circle.points[0]) == pytest.approx(opposite, abs=1e-6)
    mouse.release((18.0, 0.0))
    assert mouse.idle


@pytest.mark.parametrize(
    "press_mods, release_mods",
    [(NO_MOD, CTRL), (CTRL, NO_MOD), (NO_MOD, SHIFT), (CTRL, SHIFT)],
    ids=["Ctrl pressed", "Ctrl released", "Shift pressed", "Ctrl swapped for Shift"],
)
def test_release_with_other_modifiers_ends_drag(
    selection_plot: Callable[..., Mouse],
    press_mods: QC.Qt.KeyboardModifier,
    release_mods: QC.Qt.KeyboardModifier,
) -> None:
    """Releasing the mouse button with other modifier keys than when it was pressed
    ends the drag: the handle does not follow the mouse any more, and a new drag can
    start"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    mouse.press((10.0, 0.0), press_mods)
    mouse.move((14.0, 0.0), press_mods)
    mouse.release((14.0, 0.0), release_mods)
    assert mouse.idle
    points = circle.points.copy()
    mouse.hover((30.0, 0.0), press_mods)
    mouse.hover((35.0, 0.0), release_mods)
    np.testing.assert_array_equal(circle.points, points)
    mouse.press((14.0, 0.0))
    mouse.move((20.0, 0.0))
    mouse.release((20.0, 0.0))
    assert tuple(circle.points[1]) == pytest.approx((20.0, 0.0), abs=TOL)
    assert mouse.idle


def test_segment_ctrl_pressed_during_drag(selection_plot: Callable[..., Mouse]) -> None:
    """Pressing `Ctrl` during the drag of an end of a segment does not freeze the
    drag: the end goes on moving along the line of the segment, which is not
    rotated"""
    segment = make.segment(-10.0, 0.0, 10.0, 5.0)
    mouse = selection_plot(segment)
    mouse.press((10.0, 5.0))
    mouse.move((12.0, 10.0))
    start, end = segment.points[0].copy(), segment.points[1].copy()
    mouse.move((14.0, 20.0), CTRL)
    new_end = segment.points[1]
    assert np.linalg.norm(new_end - end) > 1.0
    before, after = end - start, new_end - start
    assert before[0] * after[1] - before[1] * after[0] == pytest.approx(0.0, abs=1e-6)
    np.testing.assert_array_equal(segment.points[0], start)
    mouse.release((14.0, 20.0), CTRL)
    assert mouse.idle


def test_annotated_circle_ctrl_pressed_during_drag(
    selection_plot: Callable[..., Mouse],
) -> None:
    """Pressing `Ctrl` during the drag of a handle of an annotated circle does not
    freeze the drag: the circle is resized around its current center"""
    annotation = make.annotated_circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(annotation)
    mouse.press((10.0, 0.0))
    mouse.move((14.0, 0.0))
    center = annotation.shape.get_center()
    mouse.move((18.0, 0.0), CTRL)
    assert tuple(annotation.shape.points[1]) == pytest.approx((18.0, 0.0), abs=TOL)
    assert annotation.shape.get_center() == pytest.approx(center, abs=1e-6)
    mouse.release((18.0, 0.0), CTRL)
    assert mouse.idle


def test_rectangle_ctrl_pressed_during_drag(
    selection_plot: Callable[..., Mouse],
) -> None:
    """Pressing `Ctrl` during the drag of a corner of a rectangle, which `Ctrl` does
    not change the resizing of, does not freeze the drag"""
    rectangle = make.rectangle(-10.0, -10.0, 10.0, 10.0)
    mouse = selection_plot(rectangle)
    mouse.press((10.0, 10.0))
    mouse.move((14.0, 14.0))
    mouse.move((18.0, 18.0), CTRL)
    assert tuple(rectangle.points[2]) == pytest.approx((18.0, 18.0), abs=TOL)
    mouse.release((18.0, 18.0), CTRL)
    assert mouse.idle


def test_shift_pressed_during_drag(selection_plot: Callable[..., Mouse]) -> None:
    """Pressing a modifier key other than `Ctrl` during a drag does not freeze it"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    mouse.press((10.0, 0.0))
    mouse.move((14.0, 0.0))
    mouse.move((18.0, 0.0), SHIFT)
    assert tuple(circle.points[1]) == pytest.approx((18.0, 0.0), abs=TOL)
    mouse.release((18.0, 0.0), SHIFT)
    assert mouse.idle


def test_move_shape_ctrl_pressed_during_drag(
    selection_plot: Callable[..., Mouse],
) -> None:
    """Pressing `Ctrl` while moving a whole shape does not freeze the drag"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    mouse.press((0.0, 0.0))
    mouse.move((4.0, 0.0))
    mouse.move((8.0, 0.0), CTRL)
    assert circle.get_center() == pytest.approx((8.0, 0.0), abs=TOL)
    mouse.release((8.0, 0.0), CTRL)
    assert mouse.idle


def test_multiple_selection_kept_when_ctrl_released_during_drag(
    selection_plot: Callable[..., Mouse],
) -> None:
    """Releasing `Ctrl` during the drag which started with `Ctrl` on a second shape
    (multiple selection) ends the drag at the release of the button, the two shapes
    staying selected"""
    first = make.circle(-30.0, 20.0, -10.0, 20.0)
    second = make.circle(10.0, -20.0, 30.0, -20.0)
    mouse = selection_plot(first, second)
    mouse.press((-10.0, 20.0))
    mouse.release((-10.0, 20.0))
    assert mouse.plot.get_selected_items() == [first]
    mouse.press((30.0, -20.0), CTRL)
    mouse.move((34.0, -20.0), CTRL)
    mouse.move((36.0, -20.0))
    mouse.release((36.0, -20.0))
    assert mouse.idle
    selected = mouse.plot.get_selected_items()
    assert len(selected) == 2 and first in selected and second in selected
    assert tuple(second.points[1]) == pytest.approx((36.0, -20.0), abs=TOL)
    points = second.points.copy()
    mouse.hover((0.0, 0.0), CTRL)
    np.testing.assert_array_equal(second.points, points)
