# -*- coding: utf-8 -*-
#
# Licensed under the terms of the BSD 3-Clause
# (see plotpy/LICENSE for details)

"""Keyboard modifiers during the drags of the selection tool (Issue #105).

The modifier keys held down when the mouse button is pressed tell which handler of the
selection tool starts the drag (e.g. `Ctrl` for the multiple selection). Once started,
the drag goes on and ends whatever the modifier keys pressed or released in the
meantime, instead of being frozen or left unfinished.

A drag during which the state of the `Ctrl` key changed is undone and redone by
restoring the geometry of the shape (supported by the shapes which `Ctrl` changes the
resizing of), as moving the handle again could not restore it.

The handlers of the selection tool share one undo history: the drags are undone and
redone one by one in the order they were done, whatever the modifier keys which
started them.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
import qtpy.QtCore as QC
import qtpy.QtGui as QG
import qtpy.QtWidgets as QW
from guidata.qthelpers import qt_app_context

from plotpy.builder import make
from plotpy.constants import X_BOTTOM, Y_LEFT
from plotpy.events import (
    MouseEventMatch,
    MouseMoveMatch,
    ObjectHandler,
    StatefulEventFilter,
    UndoGeometry,
    UndoMoveObject,
    UndoMovePoint,
)
from plotpy.items import AnnotatedShape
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

    def drag(
        self,
        path: Sequence[tuple[float, float]],
        mods: Sequence[QC.Qt.KeyboardModifier],
    ) -> None:
        """Press the left button at the first point of a path, move the mouse through
        the next points and release the button at the last one, with the keyboard
        modifiers given for each point"""
        assert len(path) == len(mods)
        self.press(path[0], mods[0])
        for xy, mod in zip(path[1:], mods[1:]):
            self.move(xy, mod)
        self.release(path[-1], mods[-1])

    def press_key(self, key: QC.Qt.Key) -> None:
        """Press a key with the `Ctrl` key held down"""
        event = QG.QKeyEvent(QC.QEvent.Type.KeyPress, key, CTRL)
        QW.QApplication.sendEvent(self.plot.canvas(), event)

    def undo(self) -> None:
        """Undo the last action of the selection tool"""
        self.press_key(QC.Qt.Key.Key_Z)

    def redo(self) -> None:
        """Redo the last action of the selection tool"""
        self.press_key(QC.Qt.Key.Key_Y)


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


#: Shapes whose resizing depends on `Ctrl`, with the path of the mouse dragging one of
#: their handles
CTRL_SHAPES = [
    pytest.param(
        lambda: make.circle(-10.0, 0.0, 10.0, 0.0),
        [(10.0, 0.0), (14.0, 0.0), (18.0, 6.0)],
        id="circle",
    ),
    pytest.param(
        lambda: make.segment(-10.0, 0.0, 10.0, 5.0),
        [(10.0, 5.0), (12.0, 10.0), (14.0, 20.0)],
        id="segment",
    ),
    pytest.param(
        lambda: make.annotated_circle(-10.0, 0.0, 10.0, 0.0),
        [(10.0, 0.0), (14.0, 0.0), (18.0, 6.0)],
        id="annotated circle",
    ),
]

#: Keyboard modifiers at the three points of a path: `Ctrl` pressed or released
#: during the drag
CTRL_PRESSED = (NO_MOD, NO_MOD, CTRL)
CTRL_RELEASED = (CTRL, CTRL, NO_MOD)


def get_points(item: QwtPlotItem) -> np.ndarray:
    """Return the points of a shape, or of the shape of an annotation"""
    return (item.shape if isinstance(item, AnnotatedShape) else item).points


@pytest.fixture(name="pushed_actions")
def fixture_pushed_actions(monkeypatch: pytest.MonkeyPatch) -> list[type]:
    """List the types of the undo actions which the object handlers push"""
    pushed: list[type] = []
    push = ObjectHandler.add_undo_move_action

    def spy(self: ObjectHandler, undo_action: Any) -> None:
        pushed.append(type(undo_action))
        push(self, undo_action)

    monkeypatch.setattr(ObjectHandler, "add_undo_move_action", spy)
    return pushed


@pytest.mark.parametrize(
    "mods", [CTRL_PRESSED, CTRL_RELEASED], ids=["pressed", "released"]
)
@pytest.mark.parametrize("factory, path", CTRL_SHAPES)
def test_undo_redo_after_ctrl_changed_during_drag(
    selection_plot: Callable[..., Mouse],
    pushed_actions: list[type],
    factory: Callable[[], QwtPlotItem],
    path: list[tuple[float, float]],
    mods: tuple[QC.Qt.KeyboardModifier, ...],
) -> None:
    """Undoing or redoing a drag during which `Ctrl` was pressed or released restores
    the exact geometry before or after the drag, with a single undo or redo: moving
    the handle again could not restore it, as `Ctrl` changes how it moves"""
    item = factory()
    mouse = selection_plot(item)
    before = get_points(item).copy()
    mouse.drag(path, mods)
    after = get_points(item).copy()
    assert not np.allclose(after, before)
    assert pushed_actions == [UndoGeometry]
    mouse.undo()
    np.testing.assert_array_equal(get_points(item), before)
    mouse.redo()
    np.testing.assert_array_equal(get_points(item), after)


def test_annotation_label_follows_undo_redo(
    selection_plot: Callable[..., Mouse],
) -> None:
    """Undoing or redoing a drag during which `Ctrl` was pressed moves the label of
    an annotation with its shape"""
    annotation = make.annotated_circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(annotation)
    label_before = annotation.label.G
    mouse.drag([(10.0, 0.0), (14.0, 0.0), (18.0, 6.0)], CTRL_PRESSED)
    label_after = annotation.label.G
    assert label_after != pytest.approx(label_before, abs=TOL)
    mouse.undo()
    assert annotation.label.G == pytest.approx(label_before, abs=1e-9)
    mouse.redo()
    assert annotation.label.G == pytest.approx(label_after, abs=1e-9)


def test_undo_redo_of_segment_moved_by_its_middle_handle(
    selection_plot: Callable[..., Mouse], pushed_actions: list[type]
) -> None:
    """The geometry saved before a drag is not altered by the shape being moved in
    place: a segment moved by its middle handle, with `Ctrl` pressed during the drag,
    is restored exactly"""
    segment = make.segment(-10.0, 0.0, 10.0, 5.0)
    mouse = selection_plot(segment)
    before = segment.points.copy()
    mouse.drag([(0.0, 2.5), (4.0, 2.5), (8.0, 2.5)], CTRL_PRESSED)
    after = segment.points.copy()
    assert after[0] == pytest.approx(before[0] + (8.0, 0.0), abs=TOL)
    assert pushed_actions == [UndoGeometry]
    mouse.undo()
    np.testing.assert_array_equal(segment.points, before)
    mouse.redo()
    np.testing.assert_array_equal(segment.points, after)


def test_undo_redo_of_successive_drags(
    selection_plot: Callable[..., Mouse], pushed_actions: list[type]
) -> None:
    """Each drag has its own undo action, restoring the geometry saved at its start
    when `Ctrl` was pressed during the drag, and moving the handle again otherwise"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    no_ctrl = (NO_MOD, NO_MOD, NO_MOD)
    initial = circle.points.copy()
    mouse.drag([(10.0, 0.0), (14.0, 0.0), (16.0, 0.0)], no_ctrl)
    after_first = circle.points.copy()
    mouse.drag([tuple(circle.points[1]), (18.0, 3.0), (20.0, 6.0)], CTRL_PRESSED)
    after_second = circle.points.copy()
    mouse.drag([tuple(circle.points[1]), (22.0, 6.0), (24.0, 6.0)], no_ctrl)
    after_third = circle.points.copy()
    assert pushed_actions == [UndoMovePoint, UndoGeometry, UndoMovePoint]
    mouse.undo()
    np.testing.assert_allclose(circle.points, after_second, rtol=0, atol=TOL)
    mouse.undo()
    np.testing.assert_array_equal(circle.points, after_first)
    mouse.undo()
    np.testing.assert_allclose(circle.points, initial, rtol=0, atol=TOL)
    mouse.redo()
    np.testing.assert_allclose(circle.points, after_first, rtol=0, atol=TOL)
    mouse.redo()
    np.testing.assert_array_equal(circle.points, after_second)
    mouse.redo()
    np.testing.assert_allclose(circle.points, after_third, rtol=0, atol=TOL)


@pytest.mark.parametrize("mods", [NO_MOD, CTRL], ids=["without Ctrl", "with Ctrl"])
def test_undo_redo_with_constant_ctrl_state(
    selection_plot: Callable[..., Mouse],
    pushed_actions: list[type],
    mods: QC.Qt.KeyboardModifier,
) -> None:
    """A drag during which the state of `Ctrl` does not change is undone and redone
    as before, by moving the handle again"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    before = circle.points.copy()
    mouse.drag([(10.0, 0.0), (14.0, 0.0), (18.0, 6.0)], (mods,) * 3)
    after = circle.points.copy()
    assert pushed_actions == [UndoMovePoint]
    mouse.undo()
    np.testing.assert_allclose(circle.points, before, rtol=0, atol=TOL)
    mouse.redo()
    np.testing.assert_allclose(circle.points, after, rtol=0, atol=TOL)


def test_undo_redo_of_shape_not_resized_by_ctrl(
    selection_plot: Callable[..., Mouse], pushed_actions: list[type]
) -> None:
    """A shape which `Ctrl` does not change the resizing of, like a rectangle, is
    undone and redone as before when `Ctrl` is pressed during the drag of a handle"""
    rectangle = make.rectangle(-10.0, -10.0, 10.0, 10.0)
    mouse = selection_plot(rectangle)
    mouse.drag([(10.0, 10.0), (14.0, 14.0), (18.0, 18.0)], CTRL_PRESSED)
    assert pushed_actions == [UndoMovePoint]
    mouse.undo()
    assert tuple(rectangle.points[2]) == pytest.approx((10.0, 10.0), abs=TOL)
    mouse.redo()
    assert tuple(rectangle.points[2]) == pytest.approx((18.0, 18.0), abs=TOL)


#: What a drag of a circle takes hold of: one of its handles, or the circle itself
HANDLE = "handle"
SHAPE = "shape"

#: Keyboard modifiers at the three points of a path: no `Ctrl`, or `Ctrl` all along
NO_CTRL = (NO_MOD,) * 3
CTRL_ALL = (CTRL,) * 3


def drag_circle(
    mouse: Mouse,
    item: QwtPlotItem,
    target: str,
    mods: tuple[QC.Qt.KeyboardModifier, ...],
) -> None:
    """Drag a handle of a circle, or the circle itself, by about 8 units to the right,
    with the keyboard modifiers given for each point of the path"""
    points = get_points(item)
    if target == HANDLE:
        x, y = points[1]
        path = [(x, y), (x + 4.0, y), (x + 8.0, y)]
    else:
        x, y = points[:2].mean(axis=0)
        path = [(x + 3.0, y + 3.0), (x + 7.0, y + 3.0), (x + 11.0, y + 3.0)]
    mouse.drag(path, mods)


#: Successive drags of a circle: the modifier keys held down when the mouse button is
#: pressed tell the handler of the selection tool which starts the drag
SUCCESSIVE_DRAGS = [
    pytest.param([(HANDLE, NO_CTRL), (SHAPE, CTRL_ALL)], id="handle, shape with Ctrl"),
    pytest.param([(HANDLE, CTRL_ALL), (SHAPE, NO_CTRL)], id="handle with Ctrl, shape"),
    pytest.param([(SHAPE, NO_CTRL), (HANDLE, CTRL_ALL)], id="shape, handle with Ctrl"),
    pytest.param(
        [(HANDLE, CTRL_PRESSED), (SHAPE, CTRL_ALL)],
        id="handle with Ctrl pressed, shape with Ctrl",
    ),
    pytest.param(
        [(HANDLE, CTRL_RELEASED), (SHAPE, NO_CTRL)],
        id="handle with Ctrl released, shape",
    ),
    pytest.param(
        [
            (HANDLE, NO_CTRL),
            (HANDLE, CTRL_ALL),
            (SHAPE, NO_CTRL),
            (HANDLE, CTRL_PRESSED),
        ],
        id="four drags",
    ),
]


@pytest.mark.parametrize("drags", SUCCESSIVE_DRAGS)
def test_undo_redo_follow_the_order_of_drags(
    selection_plot: Callable[..., Mouse],
    drags: list[tuple[str, tuple[QC.Qt.KeyboardModifier, ...]]],
) -> None:
    """The drags are undone and redone one by one in the order they were done,
    whatever the modifier keys which started them: the handlers of the selection tool
    share one undo history, instead of each undoing one of its own drags at once"""
    annotation = make.annotated_circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(annotation)
    states = [get_points(annotation).copy()]
    for target, mods in drags:
        drag_circle(mouse, annotation, target, mods)
        states.append(get_points(annotation).copy())
    for state in reversed(states[:-1]):
        mouse.undo()
        np.testing.assert_allclose(get_points(annotation), state, rtol=0, atol=TOL)
    first = get_points(annotation).copy()
    mouse.undo()
    np.testing.assert_array_equal(get_points(annotation), first)
    for state in states[1:]:
        mouse.redo()
        np.testing.assert_allclose(get_points(annotation), state, rtol=0, atol=TOL)
    last = get_points(annotation).copy()
    mouse.redo()
    np.testing.assert_array_equal(get_points(annotation), last)


def test_new_drag_forgets_the_undone_drags(
    selection_plot: Callable[..., Mouse],
) -> None:
    """A new drag forgets the drags which were undone, whatever the modifier keys
    which started it or the ones which started the undone drags"""
    annotation = make.annotated_circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(annotation)
    initial = get_points(annotation).copy()
    drag_circle(mouse, annotation, HANDLE, NO_CTRL)
    after_first = get_points(annotation).copy()
    drag_circle(mouse, annotation, SHAPE, CTRL_ALL)
    mouse.undo()
    np.testing.assert_allclose(get_points(annotation), after_first, rtol=0, atol=TOL)
    drag_circle(mouse, annotation, SHAPE, NO_CTRL)
    after_third = get_points(annotation).copy()
    mouse.redo()
    np.testing.assert_array_equal(get_points(annotation), after_third)
    mouse.undo()
    np.testing.assert_allclose(get_points(annotation), after_first, rtol=0, atol=TOL)
    mouse.undo()
    np.testing.assert_allclose(get_points(annotation), initial, rtol=0, atol=TOL)


@pytest.mark.parametrize("mods", [NO_MOD, CTRL], ids=["click", "Ctrl+click"])
def test_click_without_move_leaves_the_undo_history_alone(
    selection_plot: Callable[..., Mouse],
    pushed_actions: list[type],
    mods: QC.Qt.KeyboardModifier,
) -> None:
    """Clicking on a shape without moving the mouse adds nothing to the undo history,
    instead of adding again the previous drag (which would be undone twice) or no
    action at all (which would prevent undoing anything): the previous drag is undone
    by a single undo, and there is nothing more to undo"""
    circle = make.circle(-10.0, 0.0, 10.0, 0.0)
    mouse = selection_plot(circle)
    initial = circle.points.copy()
    drag_circle(mouse, circle, SHAPE, NO_CTRL)
    x, y = circle.points[:2].mean(axis=0)
    mouse.press((x + 3.0, y + 3.0), mods)
    mouse.release((x + 3.0, y + 3.0), mods)
    assert pushed_actions == [UndoMoveObject]
    mouse.undo()
    np.testing.assert_allclose(circle.points, initial, rtol=0, atol=TOL)
    undone = circle.points.copy()
    mouse.undo()
    np.testing.assert_array_equal(circle.points, undone)


@pytest.mark.parametrize("factory, path", CTRL_SHAPES)
def test_restore_geometry_emits_signals_of_handle_moves(
    selection_plot: Callable[..., Mouse],
    factory: Callable[[], QwtPlotItem],
    path: list[tuple[float, float]],
) -> None:
    """Restoring the geometry of a shape emits the signals which moving one of its
    handles with the mouse emits, in the same order, unless asked not to"""
    item = factory()
    mouse = selection_plot(item)
    emitted: list[tuple] = []
    for name in ("SIG_ITEM_RESIZED", "SIG_ITEM_HANDLE_MOVED", "SIG_ANNOTATION_CHANGED"):
        signal = getattr(mouse.plot, name)
        signal.connect(lambda *args, name=name: emitted.append((name, *args)))
    snapshot = item.snapshot_geometry()
    mouse.press(path[0])
    emitted.clear()
    mouse.move(path[1])
    moved = list(emitted)
    assert moved
    emitted.clear()
    item.restore_geometry(snapshot)
    assert emitted == moved
    emitted.clear()
    item.restore_geometry(snapshot, dosignal=False)
    assert not emitted
    mouse.release(path[1])


def test_snapshot_geometry_is_a_copy() -> None:
    """The snapshot of the geometry of a shape does not change with the shape, and
    the shape does not change with the snapshot it is restored from"""
    with qt_app_context(exec_loop=False):
        segment = make.segment(-10.0, 0.0, 10.0, 5.0)
        snapshot = segment.snapshot_geometry()
        segment.move_point_to(2, (4.0, 2.5))
        assert tuple(segment.points[0]) == pytest.approx((-6.0, 0.0))
        np.testing.assert_array_equal(snapshot[:2], [(-10.0, 0.0), (10.0, 5.0)])
        segment.restore_geometry(snapshot)
        snapshot += 1.0
        assert tuple(segment.points[0]) == pytest.approx((-10.0, 0.0))
