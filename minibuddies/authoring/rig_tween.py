"""Warp both drawings into the same pose before blending their premultiplied pixels."""

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QTransform

from minibuddies.authoring.rig_deform import paint_triangle
from minibuddies.plugins.motion import eased_progress
from minibuddies.plugins.packs import CELL


STEP = 8
GRID = CELL // STEP


def _surface():
    image = QImage(CELL, CELL, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    return image


def _projection(image, transform, matte):
    result = QImage(CELL, CELL, QImage.Format_RGB32)
    result.fill(matte)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setTransform(transform)
    painter.drawImage(QPointF(), image)
    painter.end()
    return result


def _errors(references, other, transform):
    """Block matching cost if the whole drawing followed this one joint."""
    # Comparing on both black and white distinguishes transparency from any solid
    # color. The mattes are never resampled into the final, transparent sprite.
    blocks = QImage(GRID, GRID, QImage.Format_RGB32)
    blocks.fill(Qt.black)
    accumulator = QPainter(blocks)
    accumulator.setCompositionMode(QPainter.CompositionMode_Plus)
    accumulator.setOpacity(0.5)
    for matte, reference in references:
        difference = _projection(other, transform, matte)
        painter = QPainter(difference)
        painter.setCompositionMode(QPainter.CompositionMode_Difference)
        painter.drawImage(0, 0, reference)
        painter.end()
        accumulator.drawImage(0, 0, difference.scaled(GRID, GRID, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    accumulator.end()
    return blocks.constBits().asstring(blocks.sizeInBytes())


def _mesh(image, bind, other, other_bind):
    """Bind only visible cells. Each endpoint has its own joint locations and weights."""
    alpha = image.convertToFormat(QImage.Format_Alpha8)
    pixels = alpha.constBits().asstring(alpha.sizeInBytes())
    joints = [(key, mat.dx(), mat.dy()) for key, mat in bind.items()]
    references = [(matte, _projection(image, QTransform(), matte)) for matte in (Qt.black, Qt.white)]
    fixed = {key for key in bind if bind[key] == other_bind[key]}
    stationary = _errors(references, other, QTransform()) if fixed else None
    errors = {key: stationary if key in fixed else _errors(references, other, other_bind[key].inverted()[0] * mat)
              for key, mat in bind.items()}
    vertices, indices, cells = [], {}, []

    def influences(x, y):
        # Prefer local controls, then check which actually carries the nearby marks
        # into the other drawing. A wrist can be closer to a ribbon than to its fingers.
        blocks = [4 * (j * GRID + i) for j in (y // STEP - 1, y // STEP)
                  for i in (x // STEP - 1, x // STEP) if 0 <= i < GRID and 0 <= j < GRID]
        distances = sorted(((x - cx) ** 2 + (y - cy) ** 2, key) for key, cx, cy in joints)
        # A blank margin near a stationary detail can match every transform equally.
        # Keep it with the stationary controls when the two patches coincide.
        unchanged = fixed and all(stationary[i:i + 3] == b"\0\0\0" for i in blocks)
        if unchanged:
            distances = [(d, key) for d, key in distances if key in fixed]
        weights = []
        for distance, key in distances[:12]:
            cost = sum(sum(errors[key][i:i + 3]) for i in blocks) / (3 * len(blocks))
            # Inverse distance alone smears thin outlines between adjacent moving parts.
            # A 4 px distance floor and a 4/255 color floor tolerate small placement errors.
            weight = 1 / ((distance + 16) ** 1.5 * (cost + 4) ** 9)
            weights.append((weight, key))
        best = sorted(weights, reverse=True)[:4]
        total = sum(w for w, _ in best)
        return [(key, w / total) for w, key in best]

    def vertex(x, y):
        if (x, y) not in indices:
            indices[x, y] = len(vertices)
            vertices.append((QPointF(x, y), influences(x, y)))
        return indices[x, y]

    for y in range(0, CELL, STEP):
        for x in range(0, CELL, STEP):
            if not any(pixels[i:i + STEP].strip(b"\0")
                       for i in range(y * CELL + x, (y + STEP) * CELL + x, CELL)):
                continue
            a, b = vertex(x, y), vertex(x + STEP, y)
            c, d = vertex(x, y + STEP), vertex(x + STEP, y + STEP)
            cells.append((a, b, c, d))
    return vertices, cells


class TweenRenderer:
    """Keep the two meshes while scrubbing. Rebind if a drawing or its keys change."""

    def __init__(self):
        self.meshes = [None, None]

    def warp(self, side, images, binds, target):
        image, bind = images[side], binds[side]
        transforms = {key: QTransform() if matrix == target[key] else matrix.inverted()[0] * target[key]
                      for key, matrix in bind.items()}
        result = _surface()
        painter = QPainter(result)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        try:
            common = next(iter(transforms.values()))
            if all(matrix == common for matrix in transforms.values()):
                painter.setTransform(common)
                painter.drawImage(QPointF(), image)
                return result

            signature = ([img.cacheKey() for img in images], binds)
            cached = self.meshes[side]
            if cached is None or cached[0] != signature:
                cached = self.meshes[side] = (signature, _mesh(image, bind, images[1 - side], binds[1 - side]))
            vertices, cells = cached[1]
            moved = [point + sum(((transforms[key].map(point) - point) * w for key, w in weights), QPointF())
                     for point, weights in vertices]
            identity = QTransform()
            for a, b, c, d in cells:
                if all(moved[i] == vertices[i][0] for i in (a, b, c, d)):
                    x, y = int(vertices[a][0].x()), int(vertices[a][0].y())
                    painter.drawImage(x, y, image, x, y, STEP, STEP)
                    continue
                paint_triangle(painter, image, identity, (vertices[a][0], vertices[b][0], vertices[c][0]),
                               (moved[a], moved[b], moved[c]))
                paint_triangle(painter, image, identity, (vertices[d][0], vertices[c][0], vertices[b][0]),
                               (moved[d], moved[c], moved[b]))
        finally:
            painter.end()
        return result

    def render(self, images, binds, target, progress):
        if not target:
            # The last bone may be removed while the timeline is still open.
            return images[0]
        weight = round(255 * eased_progress(progress, "ease-in-out"))
        layers = []
        for side, amount in enumerate((255 - weight, weight)):
            if not amount:
                continue
            layer = self.warp(side, images, binds, target)
            if amount == 255:
                return layer
            painter = QPainter(layer)
            painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            painter.fillRect(layer.rect(), QColor(0, 0, 0, amount))
            painter.end()
            layers.append(layer)
        # SourceOver would lower the opacity of even perfectly aligned, solid regions.
        painter = QPainter(layers[0])
        painter.setCompositionMode(QPainter.CompositionMode_Plus)
        painter.drawImage(0, 0, layers[1])
        painter.end()
        return layers[0]
