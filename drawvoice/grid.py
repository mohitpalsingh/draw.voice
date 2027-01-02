"""An editor-only background layer. No board entities, hit targets or history."""
from math import ceil, floor, isfinite

from .geometry import FRAME, H, W
from .viewport import WORLD

PITCH = 20.0                    # logical window pixels at 100% view zoom
RADIUS = 1.0                    # logical window pixels, independent of zoom
MAX_POINTS = 8192               # bound the one GPU buffer even on huge windows


def project_grid(transform, size):
    """Return screen-space (design px) axes and dot radius for one viewport.

    Integer multiples in world space, measured from the same world origin as the
    graph. Use nested power-of-two steps at extreme zoom, never pin dots to the
    screen. Logical window size, not the backing-buffer size, controls density:
    a Retina backing buffer supplies more samples per dot, not more dots.
    """
    scale, tx, ty = transform
    width, height = size
    if min(width, height, scale) <= 0 or not all(isfinite(x) for x in (*transform, *size)):
        return (), (), 0.
    unit = H / height
    radius = RADIUS * unit
    step = PITCH * unit * scale
    while step < 12 * unit:
        step *= 2
    while step > 40 * unit:
        step /= 2
    left, top, right, bottom = FRAME
    # The dot and its antialias fringe must stay inside the editor's canvas.
    left, top, right, bottom = left + radius, top + radius, right - radius, bottom - radius
    if right < left or bottom < top:
        return (), (), radius
    while (ceil((right-left) / step)+1) * (ceil((bottom-top) / step)+1) > MAX_POINTS:
        step *= 2

    def axis(lo, hi, origin):
        first = ceil((lo-origin) / step)
        last = floor((hi-origin) / step)
        return tuple(origin + i * step for i in range(first, last+1))

    return axis(left, right, tx), axis(top, bottom, ty), radius


def _points(xs, ys):
    """One packed array, not one Manim object or scene registration per dot."""
    import numpy as np
    points = np.zeros((len(ys), len(xs), 3), dtype=np.float32)
    points[:, :, 0] = (np.asarray(xs) - W/2) / WORLD
    points[:, :, 1] = ((H/2 - np.asarray(ys)) / WORLD)[:, None]
    return points.reshape(-1, 3)


def _cloud(points, radius):
    from manimlib import DotCloud
    from .ui_theme import GRID_DOT
    return DotCloud(points, radius=radius, color=GRID_DOT,
                    anti_alias_width=.65).set_z_index(-10)


class DotGrid:
    """One reusable batch per window. Idle paints never rebuild the point data."""

    def __init__(self):
        self.enabled = True
        self._shape = self._view = self._layout = self._size = None
        self._geometry = None
        self._populated = self._displayed = False

    def sync(self, scene, view, layout, size, presenting):
        if presenting or not self.enabled or min(size) <= 0:
            if self._displayed:
                scene.remove(self._shape)
                self._displayed = False
            return
        if self._layout is not layout or self._view != view or self._size != size:
            geometry = (view.transform(layout), size)
            if geometry != self._geometry:
                xs, ys, radius = project_grid(*geometry)
                self._populated = bool(xs and ys)
                if self._populated:
                    points = _points(xs, ys)
                    if self._shape is None:
                        self._shape = _cloud(points, radius / WORLD)
                    else:
                        self._shape.set_points(points).set_radius(radius / WORLD)
                self._geometry = geometry
            self._layout, self._view, self._size = layout, view, size
        if self._populated and not self._displayed:
            scene.add(self._shape)
            self._displayed = True
        elif self._displayed and not self._populated:
            scene.remove(self._shape)
            self._displayed = False
