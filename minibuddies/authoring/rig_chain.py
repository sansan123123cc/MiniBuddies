"""Several consecutive bends on one part. Skin the original pixels in a single mesh."""

from bisect import bisect_left
from functools import lru_cache
from math import atan2, ceil, hypot

from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QPainter, QTransform

from minibuddies.authoring.rig_deform import paint_triangle, pose_transform
from minibuddies.plugins.scenes import integer


def bend_steps(bend):
    # Keep the original fields for one-joint packs and existing IK bindings.
    return (bend, *bend.get("chain", ()))


def validate_bend(bone, bones, max_radius):
    bend = bone.get("bend")
    if bend is None:
        return
    if not bone.get("part") or not isinstance(bend, dict) or not isinstance(bend.get("chain", []), list):
        raise ValueError("휘기 설정과 연결한 파츠를 확인하세요.")
    parent = bone["id"]
    for step in bend_steps(bend):
        key = step.get("joint") if isinstance(step, dict) else None
        if not isinstance(key, str) or key not in bones or bones[key].get("parent") != parent:
            raise ValueError("휘기 관절은 앞 관절에 바로 연결된 하위 뼈를 순서대로 골라 주세요.")
        integer(step.get("radius"), 1, max_radius, "관절 변형 범위")
        if bend.get("chain") and not (bones[key]["x"] or bones[key]["y"]):
            raise ValueError("연속으로 휘는 관절은 기본 자세에서 서로 다른 위치에 놓아 주세요.")
        parent = key


def truncate_bends(bones, joint):
    """When a link is broken, keep its still-connected prefix, including on ancestor parts."""
    for bone in bones:
        bend = bone.get("bend")
        if not bend:
            continue
        if bend["joint"] == joint:
            del bone["bend"]
            continue
        for index, step in enumerate(bend.get("chain", ())):
            if step["joint"] == joint:
                if index:
                    del bend["chain"][index:]
                else:
                    del bend["chain"]
                break


def rest_links(bones, bend):
    """Map each child from its local frame into the undeformed part's frame."""
    bind = QTransform()
    for step in bend_steps(bend):
        key = step["joint"]
        bind = pose_transform(bones[key]) * bind
        yield key, bind


def _project(x, y, segments):
    # Use distance along the actual rest path. A curled strand can change axes or double back.
    best = float("inf")
    along = 0.
    for i, (px, py, dx, dy, length, start) in enumerate(segments):
        u, v = x - px, y - py
        t = u * dx + v * dy
        clipped = min(length, max(0., t))
        dist = (u - clipped * dx) ** 2 + (v - clipped * dy) ** 2
        if dist < best:
            best = dist
            along = start + (t if i == len(segments) - 1 and t > length else clipped)
    return along


def _axis(size, step, anchors):
    """Prefer cuts at sockets. Bound the mesh independently of the number of bones."""
    count = max(2, ceil(size / step))
    cuts = {0., float(size)}
    for x in anchors:
        if 0 < x < size and len(cuts) <= count and min(abs(x - c) for c in cuts) > .5:
            cuts.add(x)
    cuts = sorted(cuts)
    while len(cuts) <= count:
        i = max(range(1, len(cuts)), key=lambda j: cuts[j] - cuts[j - 1])
        cuts.insert(i, (cuts[i] + cuts[i - 1]) / 2)
    return cuts


def _strand_cuts(size, pivot, ends, radii, sign, live):
    # Narrow horizontal/vertical strands need cuts along the limb, not a full square mesh.
    cuts = {0., float(size)}
    for end, r in zip(ends, radii):
        n = 2 if live else 3
        for i in range(-n, n + 1):
            edge = pivot + sign * (end + r * i / n)
            if 0 < edge < size:
                cuts.add(edge)
    return sorted(cuts)


@lru_cache(maxsize=32)
def _mesh(width, height, px, py, links, live):
    """Bind a regular texture grid to neighboring links once, shared across animation frames."""
    x = y = distance = 0.
    segments, ends, radii = [], [], []
    for ex, ey, radius in links:
        length = hypot(ex - x, ey - y)
        if length < 1e-6:
            return ()  # A joint can pass through its parent while dragging the rest pose.
        segments.append((x, y, (ex - x) / length, (ey - y) / length, length, distance))
        distance += length
        ends.append(distance)
        radii.append(min(radius, length))
        x, y = ex, ey
    # In a shared interval let the two fades meet, never reverse or skip a joint.
    for i in range(1, len(ends)):
        length = ends[i] - ends[i - 1]
        ratio = min(1., length / (radii[i - 1] + radii[i]))
        radii[i - 1] *= ratio
        radii[i] *= ratio
    stops = [end + r for end, r in zip(ends, radii)]
    span = max(width, height)
    spacing = max(span / (8 if live else 14), min(span / 6, min(radii) * .65))
    dx, dy = segments[0][2:4]
    straight = all(abs(s[2] - dx) < 1e-7 and abs(s[3] - dy) < 1e-7 for s in segments)
    if straight and abs(dx) < 1e-7:
        xs = _axis(width, width, [px])
        ys = _strand_cuts(height, py, ends, radii, dy, live)
    elif straight and abs(dy) < 1e-7:
        xs = _strand_cuts(width, px, ends, radii, dx, live)
        ys = _axis(height, height, [py])
    else:
        xs = _axis(width, spacing, [px, *(px + x for x, _, _ in links)])
        ys = _axis(height, spacing, [py, *(py + y for _, y, _ in links)])
    grid = []
    for y in ys:
        row = []
        for x in xs:
            length = ((x - px) * dx + (y - py) * dy if straight else _project(x - px, y - py, segments))
            i = bisect_left(stops, length)
            w = 0.
            if i < len(links):
                t = max(0., 1. - (stops[i] - length) / (2 * radii[i]))
                w = t * t * (3 - 2 * t)
            row.append((QPointF(x, y), QPointF(x - px, y - py), i, w))
        grid.append(row)
    return grid


def _map(point, i, weight, matrices, pivots):
    a = matrices[i].map(point)
    if not weight:
        return a
    b = matrices[i + 1].map(point)
    # Blend around the hinge, retaining the distance from it. Plain linear skinning
    # pinches the inside of a lock of hair when adjacent bones turn in opposite directions.
    origin, target = pivots[i]
    u, v = a - origin, b - target
    d = u * (1 - weight) + v * weight
    length = hypot(d.x(), d.y())
    if length > 1e-7:
        radius = hypot(u.x(), u.y()) * (1 - weight) + hypot(v.x(), v.y()) * weight
        d *= radius / length
    return origin * (1 - weight) + target * weight + d


def _foot_rotation(bone, joint, pose, matrix):
    """Preserve the resolved sole angle when an extra bend follows a walking knee."""
    local = QPointF(*pose["ankle"])
    bind = pose_transform(joint)
    center = bind.map(local)
    direction = center - bind.map(QPointF())
    length = hypot(direction.x(), direction.y())
    if length < 1e-6:
        return None
    direction /= length
    span = max(1., min(bone["bend"]["radius"] * .55, length * .35))
    pivot = matrix.map(local)
    turn = QTransform()
    turn.rotateRadians(pose.get("foot_pitch", 0) - atan2(matrix.m12(), matrix.m11()))

    def correct(point, mapped):
        t = .5 + QPointF.dotProduct(point - center, direction) / (2 * span)
        if t <= 0:
            return mapped
        t = min(1., t)
        target = turn.map(mapped - pivot) + pivot
        return mapped + (target - mapped) * (t * t * (3 - 2 * t))
    return correct


def paint_chain(painter, image, bone, bones, transforms, first_pose, *, live=False):
    primary = transforms[bone["id"]]
    matrices, pivots, links = [primary], [], []
    scale = 1.
    knee = bone["bend"]["joint"]
    foot = (_foot_rotation(bone, bones[knee], first_pose, transforms[knee])
            if first_pose.get("ankle") is not None else None)
    changed = False
    for step, (key, bind) in zip(bend_steps(bone["bend"]), rest_links(bones, bone["bend"])):
        joint = bones[key]
        if not changed and transforms[key] != pose_transform(joint) * transforms[joint["parent"]]:
            changed = True
        inverse, valid = bind.inverted()
        if not valid:
            return False
        pivot = bind.map(QPointF())
        matrix = inverse * transforms[key]
        links.append((pivot.x(), pivot.y(), step["radius"] * scale))
        pivots.append((matrices[-1].map(pivot), transforms[key].map(QPointF())))
        matrices.append(matrix)
        scale = hypot(bind.m11(), bind.m12())
    if not changed and not foot:
        return False
    grid = _mesh(image.width(), image.height(), bone["pivot_x"], bone["pivot_y"], tuple(links), live)
    if not grid:
        return False

    batch = getattr(painter, "mesh_batch", None)
    if batch and not painter.hasClipping():
        src, dst = [], []
        for row in grid:
            for uv, pt, i, weight in row:
                mapped = _map(pt, i, weight, matrices, pivots)
                src.append(uv)
                dst.append(foot(pt, mapped) if foot else mapped)
        batch.draw(painter, image, src, dst, len(grid[0]))
        return True

    identity = QTransform()
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, False)
    try:
        previous = None
        for row in grid:
            current = [(src, _map(p, i, w, matrices, pivots)) for src, p, i, w in row]
            if foot:
                current = [(src, foot(vertex[1], mapped)) for (src, mapped), vertex in zip(current, row)]
            if previous is not None:
                for j in range(len(row) - 1):
                    a, b = previous[j], previous[j + 1]
                    c, d = current[j], current[j + 1]
                    paint_triangle(painter, image, identity, (a[0], b[0], c[0]), (a[1], b[1], c[1]))
                    paint_triangle(painter, image, identity, (d[0], c[0], b[0]), (d[1], c[1], b[1]))
            previous = current
    finally:
        painter.restore()
    return True
