"""Clip layers by another posed PNG. Masks use alpha, including soft brush edges."""
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage, QPainter


def validate_masks(masks, bones):
    sources = {}
    for mask in masks:
        bone, source = mask.get("bone"), mask.get("source")
        if (not all(isinstance(k, str) and k in bones and bones[k].get("part") for k in (bone, source))
                or bone in sources or any(type(mask.get(k, False)) is not bool for k in ("invert", "hide"))):
            raise ValueError("마스크와 대상에는 서로 다른 PNG 파츠를 하나씩 연결하세요.")
        sources[bone] = source
    for name in sources:
        seen = set()
        while name in sources:
            if name in seen:
                raise ValueError("마스크를 순환 연결할 수 없어요.")
            seen.add(name)
            if len(seen) > 8:
                raise ValueError("겹치는 마스크는 여덟 단계까지 연결할 수 있어요.")
            name = sources[name]


class MaskLayers:
    """Temporary surfaces have the destination scale, independent of the pet's zoom."""
    def __init__(self, painter, masks, draw):
        self.painter = painter
        self.draw = draw
        self.masks = {m["bone"]: m for m in masks}
        self.hidden = {m["source"] for m in masks if m.get("hide")}
        self.shared = {m["source"] for m in masks}
        self.sources = {}

    def _layer(self, key):
        p = self.painter
        device = p.device()
        image = QImage(device.width(), device.height(), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        sub = QPainter(image)
        try:
            sub.setRenderHints(p.renderHints())
            sub.setWorldTransform(p.worldTransform())
            self.draw(sub, key)
            mask = self.masks.get(key)
            if mask:
                source = self._source(mask["source"])
                sub.resetTransform()
                sub.setCompositionMode(QPainter.CompositionMode_DestinationOut if mask.get("invert")
                                       else QPainter.CompositionMode_DestinationIn)
                sub.drawImage(QPointF(), source)
        finally:
            sub.end()
        return image

    def _source(self, key):
        # Cache only within this paint call. Never reuse a mask across poses.
        if key in self.sources:
            return self.sources[key]
        image = self._layer(key)
        if len(self.sources) < 4:
            self.sources[key] = image
        return image

    def paint(self, key):
        if key in self.hidden:
            return
        if key not in self.masks and key not in self.shared:
            self.draw(self.painter, key)
            return
        result = self._source(key) if key in self.shared else self._layer(key)
        self.painter.save()
        try:
            self.painter.resetTransform()
            batch = getattr(self.painter, "mesh_batch", None)
            if batch and not self.painter.hasClipping():
                w, h = result.width(), result.height()
                corners = [QPointF(), QPointF(w, 0), QPointF(0, h), QPointF(w, h)]
                batch.draw(self.painter, result, corners, corners, 2)
            else:
                self.painter.drawImage(QPointF(), result)
        finally:
            self.painter.restore()
