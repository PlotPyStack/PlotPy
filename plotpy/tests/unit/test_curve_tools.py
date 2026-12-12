from __future__ import annotations

import warnings
from datetime import datetime
from typing import TYPE_CHECKING

import numpy as np
import pytest
import qtpy.QtCore as QC
from guidata.qthelpers import exec_dialog, qt_app_context

from plotpy.builder import make
from plotpy.coords import canvas_to_axes
from plotpy.interfaces.items import ICurveItemType
from plotpy.tests.unit.utils import (
    CLICK,
    create_window,
    drag_mouse,
    keyboard_event,
    mouse_event_at_relative_plot_pos,
)
from plotpy.tools import EditPointTool, SelectPointsTool, SelectPointTool
from plotpy.tools.curve import DownSamplingTool

if TYPE_CHECKING:
    from plotpy.items.curve.base import CurveItem
    from plotpy.plot.base import BasePlot


from plotpy.items import (
    DataInfoLabel,
    RangeBoundsInfo,
    RangeInfoLabel,
    XRangeComputation,
    XRangeSelection,
    YRangeSelection,
)
from plotpy.tools import CurveStatsTool, YRangeCursorTool
from plotpy.tools.selection import SelectTool


def get_runtime_warnings(caught: list[warnings.WarningMessage]) -> list[str]:
    """Return the messages of the recorded `RuntimeWarning` warnings"""
    return [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]


def get_range_tool_items(
    plot: BasePlot,
) -> tuple[XRangeSelection | YRangeSelection, DataInfoLabel | None, RangeInfoLabel]:
    """Return the last range selection, statistics label and cursor label of a plot

    Args:
        plot: Plot

    Returns:
        Tuple (range selection, statistics label or None, cursor label)
    """
    items = plot.get_items()
    ranges = [it for it in items if isinstance(it, (XRangeSelection, YRangeSelection))]
    cursor_labels = [it for it in items if isinstance(it, RangeInfoLabel)]
    stats_labels = [
        it
        for it in items
        if isinstance(it, DataInfoLabel) and not isinstance(it, RangeInfoLabel)
    ]
    return ranges[-1], (stats_labels or [None])[-1], cursor_labels[-1]


def get_label_lines(label: DataInfoLabel) -> list[str]:
    """Return the lines of a label below its title, after updating its text"""
    label.update_text()
    return label.get_plain_text().splitlines()[1:]


def test_curve_stat_tool_click_without_drag():
    """Test the curve stats tool when clicking without dragging.

    The X range has a zero width and contains no sample: the statistics label says
    so, the cursor label shows a zero width, and drawing them must not emit
    `RuntimeWarning` warnings.
    """
    with qt_app_context(exec_loop=False):
        win, _tool = create_window(CurveStatsTool)
        win.show()
        plot = win.manager.get_plot()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            drag_mouse(win, np.array([0.5]), np.array([0.5]))
            plot.canvas().grab()  # Draws the statistics label
        assert not get_runtime_warnings(caught)
        _xrange, stats_label, cursor_label = get_range_tool_items(plot)
        assert get_label_lines(stats_label) == ["No sample in range"]
        assert get_label_lines(cursor_label)[-1] == "∆x=0"
        exec_dialog(win)


@pytest.mark.parametrize(
    "xmin, xmax", [(20.0, 30.0), (2.5, 3.5)], ids=["outside_curve", "nan_values"]
)
def test_xrange_computation_without_finite_value(xmin: float, xmax: float) -> None:
    """Test the X-range statistics of a range without finite Y value."""
    with qt_app_context(exec_loop=False):
        x = np.linspace(0.0, 10.0, 101)
        y = np.where((x > 2.0) & (x < 4.0), np.nan, np.sin(x))
        curve = make.curve(x, y)
        xrange = XRangeSelection(xmin, xmax)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            texts = {
                label: XRangeComputation(label, curve, xrange, function).get_text()
                for label, function in CurveStatsTool.LABELFUNCS
            }
        assert not get_runtime_warnings(caught)
        assert texts["%g &lt; y &lt; %g"] == "nan &lt; y &lt; nan"


def test_curve_stat_tool_cursor_label():
    """Test the labels of the curve stats tool when the range exceeds the curve.

    The cursor label shows the range between the cursors, whatever the curve
    samples, whereas the statistics label is computed from the samples inside the
    range, or says that there is none.
    """
    with qt_app_context(exec_loop=False):
        x = np.linspace(0.0, 10.0, 101)
        curve = make.curve(x, np.sin(x))
        win, _tool = create_window(CurveStatsTool, items=[curve])
        win.show()
        plot = win.manager.get_plot()
        drag_mouse(win, np.array([0.4, 0.6]), np.array([0.5, 0.5]))
        xrange, stats_label, cursor_label = get_range_tool_items(plot)

        # Range partly outside the curve (with reversed bounds)
        xrange.set_range(20.0, 5.0)
        assert get_label_lines(cursor_label) == ["5 < x < 20", "∆x=15"]
        stats_lines = get_label_lines(stats_label)
        assert stats_lines[0] == "Samples in range: 51"
        assert "∆xsamples=5" in stats_lines

        # Range outside the curve
        xrange.set_range(20.0, 30.0)
        assert get_label_lines(cursor_label) == ["20 < x < 30", "∆x=10"]
        assert get_label_lines(stats_label) == ["No sample in range"]
        exec_dialog(win)


def test_range_cursor_label_position():
    """Test that the cursor label follows its range selection, inside the canvas"""
    with qt_app_context(exec_loop=False):
        win, _tool = create_window(CurveStatsTool)
        win.show()
        plot = win.manager.get_plot()
        drag_mouse(win, np.array([0.4, 0.6]), np.array([0.5, 0.5]))
        xrange, _stats_label, label = get_range_tool_items(plot)
        label.update_text()
        canvas_rect = QC.QRectF(plot.canvas().contentsRect())
        xmap = plot.canvasMap(label.xAxis())
        ymap = plot.canvasMap(label.yAxis())
        xmin, xmax = plot.get_axis_limits(xrange.xAxis())
        width = xmax - xmin

        for ratio in (0.3, 0.6):
            center = xmin + ratio * width
            xrange.set_range(center - 0.05 * width, center + 0.05 * width)
            x0, y0 = label.get_origin(xmap, ymap, canvas_rect)
            assert x0 == pytest.approx(xmap.transform(center))
            assert y0 == canvas_rect.bottom()

        # The label is hit where it is drawn
        x, y = label.get_top_left(xmap, ymap, canvas_rect)
        rect = label.get_text_rect()
        inside = QC.QPointF(x + rect.width() / 2, y + rect.height() / 2)
        assert label.hit_test(inside)[2]

        # Range partly outside the canvas: the label stays inside the canvas
        xrange.set_range(xmax - 0.05 * width, xmax + 10 * width)
        x, y = label.get_top_left(xmap, ymap, canvas_rect)
        assert canvas_rect.left() <= x <= canvas_rect.right() - rect.width()
        assert canvas_rect.top() <= y <= canvas_rect.bottom() - rect.height()

        # Range removed from the plot: the label is neither drawn nor hit
        plot.del_item(xrange)
        assert label.hit_test(inside) == (1000.0, None, False, None)
        exec_dialog(win)


def test_y_range_cursor_tool_label():
    """Test that the label of the Y-range cursor tool is attached to its range"""
    with qt_app_context(exec_loop=False):
        win, _tool = create_window(YRangeCursorTool)
        win.show()
        plot = win.manager.get_plot()
        drag_mouse(win, np.array([0.5, 0.5]), np.array([0.3, 0.6]))
        yrange, _stats_label, label = get_range_tool_items(plot)
        assert isinstance(yrange, YRangeSelection)
        ymin, ymax = sorted(yrange.get_range())
        assert get_label_lines(label) == [
            f"{ymin:g} < y < {ymax:g}",
            f"∆y={ymax - ymin:g}",
        ]
        canvas_rect = QC.QRectF(plot.canvas().contentsRect())
        xmap = plot.canvasMap(label.xAxis())
        ymap = plot.canvasMap(label.yAxis())
        x0, y0 = label.get_origin(xmap, ymap, canvas_rect)
        assert x0 == canvas_rect.right()
        assert y0 == pytest.approx(ymap.transform(0.5 * (ymin + ymax)))
        exec_dialog(win)


def test_range_bounds_info_datetime_axis():
    """Test that the cursor bounds are formatted as dates on a datetime axis"""
    with qt_app_context(exec_loop=False):
        t0 = datetime(2026, 1, 1, 12).timestamp()
        x = t0 + np.arange(0.0, 3600.0, 60.0)
        win, _tool = create_window(CurveStatsTool, items=[make.curve(x, np.sin(x))])
        plot = win.manager.get_plot()
        plot.set_axis_datetime("bottom", format="%H:%M:%S")
        xrange = make.xrange(t0 + 1200.0, t0 + 600.0)
        plot.add_item(xrange)
        texts = [
            RangeBoundsInfo(label, xrange, function).get_text()
            for label, function in CurveStatsTool.CURSOR_LABELFUNCS
        ]
        start = plot.format_coordinate_value(t0 + 600.0, "bottom")
        end = plot.format_coordinate_value(t0 + 1200.0, "bottom")
        assert texts == [f"{start} &lt; x &lt; {end}", "∆x=600"]
        assert ":" in start


def test_curve_stat_tool():
    """Test the curve stats tool."""
    with qt_app_context(exec_loop=False):
        win, _tool = create_window(CurveStatsTool)
        win.show()
        plot = win.manager.get_plot()

        original_stat_items = [
            item
            for item in plot.get_items()
            if isinstance(item, (DataInfoLabel, XRangeSelection))
        ]

        drag_mouse(win, np.array([0.4, 0.6]), np.array([0.5, 0.5]))

        new_stat_items = [
            item
            for item in plot.get_items()
            if isinstance(item, (DataInfoLabel, XRangeSelection))
        ]

        assert len(new_stat_items) == len(original_stat_items) + 3

        # There should be two more new DataInfoLabel (statistics and cursor labels)
        # and one new XRangeSelection compared to the original plot items (before
        # mouse drag)

        win.manager.add_tool(SelectTool).activate()
        plot.unselect_all()

        mouse_event_at_relative_plot_pos(win, (0.5, 0.5), CLICK)
        selected_items = plot.get_selected_items()
        assert len(selected_items) == 1 and isinstance(
            selected_items[0], XRangeSelection
        )
        range_item: XRangeSelection = selected_items[0]

        x00, x01, y0 = range_item.get_handles_pos()
        drag_mouse(win, np.linspace(0.5, 0.9, 100), np.full(100, 0.5))
        x10, x11, y1 = range_item.get_handles_pos()

        assert x00 < x10 and x01 < x11 and y0 == y1

        curve_item: CurveItem = plot.get_items(item_type=ICurveItemType)[0]  # type: ignore
        current_pos = canvas_to_axes(curve_item, QC.QPointF(x10, y1))
        x_min, _ = plot.get_axis_limits(curve_item.xAxis())

        assert current_pos is not None
        range_item.move_shape(current_pos, (x_min, 0))
        assert np.isclose(range_item.get_range()[0], x_min)

        exec_dialog(win)


def test_free_select_point_tool():
    """Test the free select point tool."""
    with qt_app_context(exec_loop=False):
        win, tool = create_window(SelectPointTool)
        win.show()
        mouse_event_at_relative_plot_pos(win, (0.5, 0.5), CLICK)
        assert tool.get_coordinates() is not None
        exec_dialog(win)


def test_contrained_select_point_tool():
    """Test the constrained select point tool contrained to a CurveItem."""
    with qt_app_context(exec_loop=False):
        win, tool = create_window(SelectPointTool)
        win.show()
        tool.on_active_item = True

        mouse_event_at_relative_plot_pos(win, (0.5, 0.5), CLICK)
        coor = tool.get_coordinates()
        curve_item: CurveItem = win.manager.get_plot().get_active_item()  # type: ignore
        arr_x, arr_y = curve_item.get_data()
        assert coor is not None

        x, y = coor
        assert np.where(arr_x == x)[0] == np.where(arr_y == y)[0]
        exec_dialog(win)


def test_select_points_tool():
    """Test the select points tool constrained to a CurveItem."""
    with qt_app_context(exec_loop=False):
        win, tool = create_window(tool_class=SelectPointsTool)
        mod = QC.Qt.KeyboardModifier.ControlModifier

        mouse_event_at_relative_plot_pos(win, (0.4, 0.5), CLICK, mod)
        assert len(tool.get_coordinates() or ()) == 1

        mouse_event_at_relative_plot_pos(win, (0.5, 0.5), CLICK, mod)
        mouse_event_at_relative_plot_pos(win, (0.8, 0.8), CLICK, mod)
        print(tool.get_coordinates())
        assert len(tool.get_coordinates() or ()) == 3

        mouse_event_at_relative_plot_pos(win, (0.8, 0.8), CLICK, mod)
        assert len(tool.get_coordinates() or ()) == 2

        mouse_event_at_relative_plot_pos(win, (0.7, 0.5), CLICK, mod)
        assert len(tool.get_coordinates() or ()) == 3

        mouse_event_at_relative_plot_pos(win, (0.1, 0.1), CLICK)
        assert len(tool.get_coordinates() or ()) == 1

        coor = tool.get_coordinates()
        assert coor is not None
        x, y = coor[0]
        curve_item: CurveItem = win.manager.get_plot().get_active_item()  # type: ignore
        arr_x, arr_y = curve_item.get_data()
        assert np.where(arr_x == x)[0] == np.where(arr_y == y)[0]

        exec_dialog(win)


def test_edit_point_tool():
    """Test the edit point tool for a CurveItem."""
    with qt_app_context(exec_loop=False):
        win, tool = create_window(EditPointTool)
        win.show()
        curve_item: CurveItem = win.manager.get_plot().get_active_item()  # type: ignore
        orig_x, orig_y = curve_item.get_data()

        assert orig_x is not None and orig_y is not None
        orig_x, orig_y = orig_x.copy(), orig_y.copy()

        assert tool is not None

        # must activate downsampling because the curve is too dense so the selection
        # distance threshold is too small for the programmed drag to select the first
        # point
        curve_item.param.dsamp_factor = 20
        win.manager.add_tool(DownSamplingTool).activate()
        # The steps must be very small to ensure the mouse passes close
        # enough to the first point of the curve to move it (distance < threshold)
        n = 1000
        min_v, max_v = 0, 1
        x_path = np.full(n, min_v)
        y_path = np.linspace(max_v, min_v, n)
        drag_mouse(win, x_path, y_path)

        x_path = np.full(n, max_v)

        drag_mouse(win, x_path, y_path)
        curve_changes = tool.get_changes()[curve_item]

        x_arr, y_arr = curve_item.get_data()
        for i, (x, y) in curve_changes.items():
            assert x == x_arr[i]
            assert y == y_arr[i]

        x_arr, y_arr = tool.get_arrays()
        assert x_arr is not None and y_arr is not None

        x_arr, y_arr = tool.get_initial_arrays()
        assert x_arr is not None and y_arr is not None

        # Reset the arrays and deletes the changes
        keyboard_event(win, QC.Qt.Key.Key_Z, QC.Qt.KeyboardModifier.ControlModifier)

        assert len(curve_changes) == 0

        restored_x, restored_y = curve_item.get_data()
        assert restored_x is not None and restored_y is not None
        assert np.allclose(orig_x, restored_x)
        assert np.allclose(orig_y, restored_y)

        mouse_event_at_relative_plot_pos(win, (0.5, 0.5), CLICK)
        tool.trigger_insert_point_at_selection()

        new_x, new_y = curve_item.get_data()
        assert len(new_x) == len(orig_x) + 1 and len(new_y) == len(orig_y) + 1

        tool.reset_arrays()
        assert tool.get_changes() == {}
        x_arr, y_arr = curve_item.get_data()
        assert np.isin(x_arr, orig_x).all() and np.isin(y_arr, orig_y).all()

        exec_dialog(win)


if __name__ == "__main__":
    test_curve_stat_tool()
    test_curve_stat_tool_cursor_label()
    test_range_cursor_label_position()
    test_y_range_cursor_tool_label()
    test_free_select_point_tool()
    test_contrained_select_point_tool()
    test_select_points_tool()
    test_edit_point_tool()
