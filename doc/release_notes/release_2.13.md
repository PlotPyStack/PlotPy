# Version 2.13 #

## PlotPy Version 2.13.0 ##

✨ New features:

* **Symmetric contrast range adjustment** — In the contrast adjustment panel, holding down the `Ctrl` key while dragging a bound of the contrast range now expands or shrinks the range symmetrically around its center, which stays unchanged: the contrast can be widened or narrowed around a level of interest in a single gesture, as `Ctrl`-dragging a handle of a circle or an ellipse changes its size without moving its center. Dragging a bound without `Ctrl`, or the middle handle, still moves this bound only, or the whole range. Such a drag is refused when the bounds would meet or cross each other, or, with the Z-axis logarithmic scale, when a bound would become lower than or equal to zero: the range keeps its last valid value (closes [Issue #104](https://github.com/PlotPyStack/PlotPy/issues/104))

🛠️ Bug fixes:

* **Dragging shapes with modifier keys** — Pressing or releasing a modifier key (e.g. `Ctrl`) while dragging a shape, one of its handles or a bound of the contrast range no longer freezes the drag: the shape keeps following the mouse pointer, and the `Ctrl` key is taken into account as soon as it is pressed or released (e.g. a circle is resized around its center only while `Ctrl` is held down). Releasing the mouse button after the modifier keys changed is no longer ignored either: the shape used to keep following the mouse pointer, even with no button pressed, until the next click (fixes [Issue #105](https://github.com/PlotPyStack/PlotPy/issues/105))

* **Rendering infinite pixels** — Positive and negative infinity are now drawn like NaN in scalar images: they use the image background instead of appearing as valid low values. This only changes rendering, not the image data or numeric resampling (fixes [Issue #102](https://github.com/PlotPyStack/PlotPy/issues/102)).

* **Images with infinite values** — Images containing infinite values (e.g. the result of a division by an image containing zeros) could not be shown: adding them to a plot failed with `ValueError: cannot convert float NaN to integer`, as their automatic LUT range was infinite, and creating them with outlier elimination (e.g. `make.image(data, eliminate_outliers=0.1)`) failed with `ValueError: autodetected range of [-inf, inf] is not finite`. Infinite values are now ignored, like NaN values, by the automatic LUT range (when creating an image, when setting its data, and with the "Full range" button of the contrast adjustment panel) and by the histogram used for outlier elimination and shown in the contrast adjustment panel. The new `get_finite_range` function of `plotpy.mathutils.arrayfuncs` returns the range of the finite values of an array (fixes [Issue #100](https://github.com/PlotPyStack/PlotPy/issues/100))
