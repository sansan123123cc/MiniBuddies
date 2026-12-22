"""Two-bone deformation of a transparent PNG part around a joint."""

from math import atan2, ceil, cos, hypot, sin, tan

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QPainter, QPainterPath, QPolygonF, QTransform

from minibuddies.plugins.motion import eased_progress


def pose_transform(pose):
    transform = QTransform()
    transform.translate(pose["x"], pose["y"])
    transform.rotate(pose["angle"])
    size = pose["scale"] / 100
    transform.scale(size, size * pose.get("stretch", 100) / 100)
    return transform


def paint_triangle(painter, image, to_axis, source, target):
    origin, across, down = source
    at, right, bottom = target
    x_basis = (right - at) / (across.x() - origin.x())
    y_basis = (bottom - at) / (down.y() - origin.y())
    shift = at - x_basis * origin.x() - y_basis * origin.y()
    world = QTransform(x_basis.x(), x_basis.y(), y_basis.x(), y_basis.y(), shift.x(), shift.y())
    if not world.isInvertible():
        return
    path = QPainterPath()
    path.addPolygon(QPolygonF([at, right, bottom]))
    path.closeSubpath()
    painter.save()
    # Rasterize internal clip edges without antialiasing so adjacent triangles meet.
    painter.setClipPath(path, Qt.IntersectClip)
    painter.setWorldTransform(to_axis * world, True)
    painter.drawImage(QPointF(), image)
    painter.restore()


def bend_section(primary, secondary, length, radius, angle, x, ys):
    """Round the corner with an arc tangent to both bones, preserving the section's thickness."""
    start = length - radius
    if x <= start:
        return [primary.map(QPointF(x, y)) for y in ys]
    if x >= length + radius:
        return [secondary.map(QPointF(x, y)) for y in ys]
    t = (x - start) / (2 * radius)
    weight = eased_progress(t, "ease-in-out")
    if abs(angle) < 1e-5:
        return [primary.map(QPointF(x, y)) * (1 - weight) + secondary.map(QPointF(x, y)) * weight for y in ys]

    # Work in the parent's local space so scaling the parent also scales the bend.
    curvature_radius = radius / tan(angle / 2)
    c, s = cos(t * angle), sin(t * angle)
    center = QPointF(start + curvature_radius * s, curvature_radius * (1 - c))
    rotated = QTransform()
    rotated.translate(length, 0)
    rotated.rotateRadians(angle)
    rotated.translate(-length, 0)
    rotated *= primary
    result = []
    for y in ys:
        point = QPointF(x, y)
        # Translation and scale on the child are independent of its rotation.
        offset = secondary.map(point) - rotated.map(point)
        result.append(primary.map(center + QPointF(-s * y, c * y)) + offset * weight)
    return result


def paint_strip(painter, image, to_axis, transform, left, right, bounds):
    """Regions outside the bend are affine; one transformed strip suffices."""
    painter.save()
    painter.setWorldTransform(transform, True)
    painter.setClipRect(QRectF(left, bounds.top(), right - left, bounds.height()), Qt.IntersectClip)
    painter.setWorldTransform(to_axis, True)
    painter.drawImage(QPointF(), image)
    painter.restore()


def paint_bent_part(painter, image, bone, joint, primary, secondary, ankle=None, foot_pitch=0, *, live=False):
    bind = pose_transform(joint)
    if secondary == bind * primary and ankle is None:
        return False
    length = hypot(joint["x"], joint["y"])
    direction = QPointF(joint["x"] / length, joint["y"] / length) if length else QPointF(1, 0)
    axis = QTransform(direction.x(), -direction.y(), direction.y(), direction.x(), 0, 0)
    to_axis = QTransform.fromTranslate(-bone["pivot_x"], -bone["pivot_y"]) * axis
    bounds = to_axis.mapRect(QRectF(image.rect()))
    from_axis = axis.inverted()[0]
    primary_axis = from_axis * primary
    secondary_axis = from_axis * bind.inverted()[0] * secondary
    radius = bone["bend"]["radius"]
    start, end = length - radius, length + radius
    relative = secondary_axis * primary_axis.inverted()[0]
    angle = atan2(relative.m12(), relative.m11())
    # The live canvas is reduced to a 256 px cell. Spend triangles on visible
    # curvature; the full authoring/export mesh keeps its previous precision.
    subdivisions = max(2, ceil(abs(angle) * 3)) if live else max(6, ceil(abs(angle) * 9))
    cuts = [bounds.left()]
    for i in range(subdivisions + 1):
        cut = start + (end - start) * i / subdivisions
        if bounds.left() + 1e-6 < cut < bounds.right() - 1e-6:
            cuts.append(cut)
    cuts.append(bounds.right())
    ankle_x, span = 0., 0.
    if ankle is not None:
        # Counter-rotate the shoe around the solved ankle. Keep the calf continuous
        # across a short transition instead of introducing a seam in the PNG.
        local = QPointF(*ankle)
        pivot = secondary.map(local)
        ankle_x = axis.map(bind.map(local)).x()
        span = max(1.0, min(radius * 0.55, (ankle_x - length) * 0.35))
        turn = QTransform()
        turn.rotateRadians(foot_pitch - atan2(secondary.m12(), secondary.m11()))
        if live:
            shoe_axis = (secondary_axis * QTransform.fromTranslate(-pivot.x(), -pivot.y()) * turn
                         * QTransform.fromTranslate(pivot.x(), pivot.y()))
        steps = 2 if live else 3
        for step in range(-steps, steps + 1):
            cut = ankle_x + step * span / steps
            if bounds.left() < cut < bounds.right():
                cuts.append(cut)
        cuts = sorted(set(cuts))

    # Split near the centerline so a folded inner edge cannot skew the outer outline.
    rows = [bounds.top(), bounds.bottom()]
    if bounds.top() < -1e-6 and bounds.bottom() > 1e-6 and (not live or abs(angle) > .7 or ankle):
        rows.insert(1, 0)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, False)
    def section(x):
        points = bend_section(primary_axis, secondary_axis, length, radius, angle, x, rows)
        if ankle is None or x <= ankle_x - span:
            return points
        mix = eased_progress(min(1, (x - ankle_x + span) / (2 * span)), "ease-in-out")
        return [p + (turn.map(p - pivot) + pivot - p) * mix for p in points]

    batch = getattr(painter, "mesh_batch", None)
    if batch and not painter.hasClipping():
        try:
            inverse = to_axis.inverted()[0]
            src = [inverse.map(QPointF(x, y)) for x in cuts for y in rows]
            dst = [pt for x in cuts for pt in section(x)]
            batch.draw(painter, image, src, dst, len(rows))
        finally:
            painter.restore()
        return True
    previous = section(cuts[0])
    for left, right in zip(cuts, cuts[1:]):
        if live:
            affine = None
            if right <= start and (ankle is None or right <= ankle_x - span):
                affine = primary_axis
            elif left >= end:
                if ankle is None or right <= ankle_x - span:
                    affine = secondary_axis
                elif left >= ankle_x + span:
                    affine = shoe_axis
            if affine is not None:
                paint_strip(painter, image, to_axis, affine, left, right, bounds)
                previous = section(right)
                continue
        current = section(right)
        for index, (top, bottom) in enumerate(zip(rows, rows[1:])):
            top_left, top_right = QPointF(left, top), QPointF(right, top)
            bottom_left, bottom_right = QPointF(left, bottom), QPointF(right, bottom)
            paint_triangle(painter, image, to_axis, (top_left, top_right, bottom_left),
                           (previous[index], current[index], previous[index + 1]))
            paint_triangle(painter, image, to_axis, (bottom_right, bottom_left, top_right),
                           (current[index + 1], previous[index + 1], current[index]))
        previous = current
    painter.restore()
    return True
