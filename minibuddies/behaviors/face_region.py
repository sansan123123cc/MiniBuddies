"""Bind a small expression patch to the neutral head before mesh deformation."""
from PyQt5.QtCore import QPointF, QRectF
from PyQt5.QtGui import QColor, QImage, QLinearGradient, QPainter


def subrect(rect, region):
    left, top, right, bottom = region
    return QRectF(rect.x() + rect.width()*left/100, rect.y() + rect.height()*top/100,
                  rect.width()*(right-left)/100, rect.height()*(bottom-top)/100)


def _feather(image, rect):
    """Fade just the edge of the selection. Outside pixels contribute no colour."""
    mask = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
    mask.fill(0)
    p = QPainter(mask)
    p.drawImage(QPointF(), image)
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    for end in (rect.topRight(), rect.bottomLeft()):
        gradient = QLinearGradient(rect.topLeft(), end)
        for pos, alpha in ((0., 0), (.065, 255), (.935, 255), (1., 0)):
            gradient.setColorAt(pos, QColor(255, 255, 255, alpha))
        p.fillRect(mask.rect(), gradient)
    p.end()
    return mask


def expression_texture(sk, head, item):
    """Art is immutable for a Program. Bound cache size for high-resolution expressions."""
    original = sk.renderer.images[head["part"]]
    key = (head["part"], item["part"], tuple(item["region"]), item.get("angle"), item.get("size"),
           item.get("x"), item.get("y"))
    if key in sk.expressions:
        return sk.expressions[key]
    ref = sk.rects[head["part"]]
    bounds = sk.rects[item["part"]]
    overlay = _feather(sk.renderer.images[item["part"]], subrect(bounds, item["region"]))
    target = original.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(target)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    p.translate(ref.center())
    p.rotate(item.get("angle", 0))
    scale = ref.height()/bounds.height() * item.get("size", 100)/100
    p.scale(scale, scale)
    anchor = bounds.topLeft() + QPointF(bounds.width()*item.get("x", 50)/100, bounds.height()*item.get("y", 50)/100)
    p.drawImage(-anchor, overlay)
    p.end()
    while sk.expressions and sum(x.sizeInBytes() for x in sk.expressions.values()) + target.sizeInBytes() > 16*1024*1024:
        sk.expressions.pop(next(iter(sk.expressions)))
    sk.expressions[key] = target
    return target
