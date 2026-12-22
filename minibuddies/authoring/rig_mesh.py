"""Free-form lattices in texture space. Zero offsets are not serialized.

Control points use thousandths of the part, so an expression sheet and a
larger neutral drawing can share one mesh. Rows run from the top down.
"""
from functools import lru_cache

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QImage, QPainter, QTransform

from minibuddies.authoring.rig_deform import paint_triangle
from minibuddies.plugins.scenes import integer


MAX_DIVISIONS = 16


def validate_meshes(meshes, bones):
    if not isinstance(meshes, dict):
        raise ValueError("메시 설정을 확인하세요.")
    for name, grid in meshes.items():
        if name not in bones or not bones[name].get("part") or not isinstance(grid, dict):
            raise ValueError("메시에 사용할 파츠 그림을 연결하세요.")
        for axis, field in (("xs", "cols"), ("ys", "rows")):
            n = integer(grid.get(field), 1, MAX_DIVISIONS, "메시 분할 수")
            if axis in grid:
                values = grid[axis]
                if not isinstance(values, list) or len(values) != n+1 or values[0] != 0 or values[-1] != 1000:
                    raise ValueError("메시 격자의 양쪽 끝과 분할 수를 확인하세요.")
                prev = -1
                for value in values:
                    prev = integer(value, prev+1, 1000, "메시 격자")


def validate_points(points, grid):
    if not grid or not isinstance(points, list):
        raise ValueError("파츠의 메시와 변형 키를 확인하세요.")
    count = (grid["cols"]+1) * (grid["rows"]+1)
    indices = set()
    for pt in points:
        if not isinstance(pt, list) or len(pt) != 3:
            raise ValueError("메시 점의 번호와 이동량을 확인하세요.")
        idx = integer(pt[0], 0, count-1, "메시 점")
        if idx in indices:
            raise ValueError("같은 메시 점을 두 번 지정했어요.")
        indices.add(idx)
        for v in pt[1:]:
            integer(v, -1000, 1000, "메시 이동량")


def mixed_points(a, b, t, initial=()):
    """Add sparse shape deltas to the current shape. Only immutable tuples enter the cache."""
    offsets = {i: (x, y) for i, x, y in initial}
    for points, weight in ((a, 1.-t), (b, t)):
        if weight:
            for i, x, y in points:
                u, v = offsets.get(i, (0., 0.))
                offsets[i] = (u + weight*x, v + weight*y)
    return tuple((i, x, y) for i, (x, y) in sorted(offsets.items()) if abs(x)+abs(y) > 1e-6)


def coordinates(mesh):
    return tuple(tuple(mesh[axis]) if axis in mesh else tuple(i*1000/mesh[count] for i in range(mesh[count]+1))
                 for axis, count in (("xs", "cols"), ("ys", "rows")))


@lru_cache(maxsize=64)
def _lattice(axes, w, h):
    xs, ys = axes
    return tuple(QPointF(x*w/1000, y*h/1000) for y in ys for x in xs)


def lattice(mesh, w, h, offsets):
    rest = _lattice(coordinates(mesh), w, h)
    current = list(rest)
    for i, x, y in offsets:
        current[i] = rest[i] + QPointF(x*w/1000, y*h/1000)
    return rest, current


def paint_mesh(painter, image, grid, offsets):
    """Fill unchanged spans at once and deform only cells touching a moving point."""
    if not offsets:
        painter.drawImage(QPointF(), image)
        return
    src, dst = lattice(grid, image.width(), image.height(), offsets)
    nx, ny = grid["cols"], grid["rows"]
    batch = getattr(painter, "mesh_batch", None)
    if batch and not painter.hasClipping():
        batch.draw(painter, image, src, dst, nx+1)
        return
    changed = {i for i, _, _ in offsets}
    axis = QTransform()
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, False)
    try:
        for y in range(ny):
            start = y * (nx+1)
            first = start
            for a in range(start, start+nx):
                b, c, d = a+1, a+nx+1, a+nx+2
                if changed.isdisjoint((a, b, c, d)):
                    continue
                if first < a:
                    area = QRectF(src[first], src[c])
                    painter.drawImage(area, image, area)
                paint_triangle(painter, image, axis, (src[a], src[b], src[c]), (dst[a], dst[b], dst[c]))
                paint_triangle(painter, image, axis, (src[d], src[c], src[b]), (dst[d], dst[c], dst[b]))
                first = b
            if first < start+nx:
                area = QRectF(src[first], src[start+2*nx+1])
                painter.drawImage(area, image, area)
    finally:
        painter.restore()


def warped_texture(image, mesh, offsets):
    """For a part with hinges, deform in bind space before applying the chain."""
    surface = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
    surface.fill(Qt.transparent)
    painter = QPainter(surface)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    try:
        paint_mesh(painter, image, mesh, offsets)
    finally:
        painter.end()
    return surface
