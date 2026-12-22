"""Optional Qt OpenGL surface for live poses. The 256px PNG format stays fixed."""
from PyQt5.QtCore import Qt, QThread
from PyQt5.QtGui import QGuiApplication, QImage, QPainter


class _GLSurface:
    """A single reusable offscreen target, owned only by the GUI thread."""
    def __init__(self):
        from PyQt5.QtGui import QOffscreenSurface, QOpenGLContext

        self.context = QOpenGLContext()
        if not self.context.create():
            raise RuntimeError("OpenGL context unavailable")
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        if not self.surface.isValid():
            raise RuntimeError("Offscreen surface unavailable")
        self.buffer = self.batch = None
        QGuiApplication.instance().aboutToQuit.connect(self.close)

    def close(self):
        if self.buffer and self.context.makeCurrent(self.surface):
            if self.batch:
                self.batch.close()
                self.batch = None
            self.buffer = None
            self.context.doneCurrent()

    def render(self, width, height, draw):
        from PyQt5.QtGui import (QOpenGLContext, QOpenGLFramebufferObject,
                                 QOpenGLFramebufferObjectFormat, QOpenGLPaintDevice)

        previous = QOpenGLContext.currentContext()
        old_surface = previous.surface() if previous else None
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError("OpenGL context lost")
        try:
            if self.batch is None:
                # A masked rig must not mix Qt's cached GL image bindings with
                # temporary mask textures. Fall back to raster if batching is unavailable.
                from minibuddies.behaviors.rig_gl_mesh import MeshBatch
                self.batch = MeshBatch(self.context)
            if not self.buffer or self.buffer.width() != width or self.buffer.height() != height:
                fmt = QOpenGLFramebufferObjectFormat()
                fmt.setAttachment(QOpenGLFramebufferObject.CombinedDepthStencil)
                self.buffer = QOpenGLFramebufferObject(width, height, fmt)
            fbo = self.buffer
            if not fbo.isValid() or not fbo.bind():
                raise RuntimeError("Framebuffer unavailable")
            try:
                device = QOpenGLPaintDevice(width, height)
                painter = QPainter(device)
                painter.mesh_batch = self.batch
                if not painter.isActive():
                    raise RuntimeError("OpenGL painter unavailable")
                try:
                    painter.setCompositionMode(QPainter.CompositionMode_Source)
                    painter.fillRect(0, 0, width, height, Qt.transparent)
                    painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
                    draw(painter)
                finally:
                    painter.end()
                image = fbo.toImage()
                if image.isNull():
                    raise RuntimeError("Framebuffer readback failed")
                return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            finally:
                fbo.release()
        finally:
            self.context.doneCurrent()
            if previous and old_surface:
                previous.makeCurrent(old_surface)


_surface = None
_failure = ""


def gl_failure():
    return _failure


def surface(width, height, draw, backend):
    """Never require PyOpenGL, a GPU, or a display for CPU-only pack import."""
    global _surface, _failure
    if backend == "opengl" and not _failure:
        app = QGuiApplication.instance()
        if app and app.thread() == QThread.currentThread():
            try:
                if _surface is None:
                    _surface = _GLSurface()
                return _surface.render(width, height, draw), "opengl"
            except (ImportError, RuntimeError, AttributeError, TypeError) as error:
                # Don't retry a failed context on every animation tick.
                _failure = str(error) or "OpenGL"
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    try:
        draw(painter)
    finally:
        painter.end()
    return image, "cpu"
