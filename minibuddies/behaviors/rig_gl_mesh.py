"""Draw a deformed grid in one native call instead of clipping a PNG per triangle.

Only instantiated by an offscreen OpenGL painter with a current desktop context.
The CPU renderer and archive importer do not import these bindings.
"""
from array import array
from collections import OrderedDict
from functools import lru_cache

from PyQt5.QtGui import (
    QImage, QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture,
    QOpenGLVersionProfile,
)


_VERTEX = """
attribute vec4 positionUV;
varying vec2 uv;
void main() {
    gl_Position = vec4(positionUV.xy, 0.0, 1.0);
    uv = positionUV.zw;
}
"""
_FRAGMENT = """
varying vec2 uv;
uniform sampler2D picture;
uniform float opacity;
void main() {
    if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) discard;
    gl_FragColor = texture2D(picture, uv) * opacity;
}
"""
GL_TRIANGLES, GL_FLOAT = 0x0004, 0x1406
GL_BLEND, GL_ONE, GL_ONE_MINUS_SRC_ALPHA = 0x0BE2, 1, 0x0303
GL_TEXTURE0 = 0x84C0
TEXTURE_BUDGET = 32 * 1024 * 1024


@lru_cache(maxsize=48)
def _indices(cols, rows):
    return tuple(i for y in range(rows-1) for x in range(cols-1)
                 for a in (y*cols+x,) for i in (a, a+1, a+cols, a+cols+1, a+cols, a+1))


class MeshBatch:
    def __init__(self, context):
        profile = QOpenGLVersionProfile()
        profile.setVersion(2, 0)
        self.gl = context.versionFunctions(profile)
        if not self.gl or not self.gl.initializeOpenGLFunctions():
            raise RuntimeError("OpenGL 2.0 bindings unavailable")
        self.program = program = QOpenGLShaderProgram()
        if (not program.addShaderFromSourceCode(QOpenGLShader.Vertex, _VERTEX)
                or not program.addShaderFromSourceCode(QOpenGLShader.Fragment, _FRAGMENT)
                or not program.link()):
            raise RuntimeError(program.log())
        self.attribute = program.attributeLocation("positionUV")
        self.buffer = QOpenGLBuffer()
        if not self.buffer.create():
            raise RuntimeError("GL vertex buffer unavailable")
        self.buffer.setUsagePattern(QOpenGLBuffer.StreamDraw)
        self.textures = OrderedDict()
        self.count = 0

    def close(self):
        for _, texture in self.textures.values():
            texture.destroy()
        self.textures.clear()
        self.buffer.destroy()
        self.program.removeAllShaders()

    def texture(self, image):
        key = image.cacheKey()
        if key in self.textures:
            self.textures.move_to_end(key)
            return self.textures[key][1]
        # Keep texture interpolation in premultiplied alpha, as on the raster path.
        rgba = image.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
        rgba.reinterpretAsFormat(QImage.Format_RGBA8888)
        texture = QOpenGLTexture(rgba, QOpenGLTexture.DontGenerateMipMaps)
        if not texture.isCreated():
            raise RuntimeError("GL texture unavailable")
        texture.setMinMagFilters(QOpenGLTexture.Linear, QOpenGLTexture.Linear)
        texture.setWrapMode(QOpenGLTexture.ClampToEdge)
        self.textures[key] = (rgba.sizeInBytes(), texture)
        while len(self.textures) > 1 and sum(size for size, _ in self.textures.values()) > TEXTURE_BUDGET:
            self.textures.popitem(last=False)[1][1].destroy()
        return texture

    def draw(self, p, image, src, dst, cols):
        transform = p.combinedTransform()
        width, height = p.device().width(), p.device().height()
        u, v = 1./image.width(), 1./image.height()
        sx, sy = 2./width, -2./height
        vertices = []
        for a, b in zip(src, dst):
            pt = transform.map(b)
            vertices.append((pt.x()*sx-1, pt.y()*sy+1, a.x()*u, a.y()*v))
        data = array("f")
        for i in _indices(cols, len(src)//cols):
            data.extend(vertices[i])

        gl = self.gl
        p.beginNativePainting()
        try:
            gl.glActiveTexture(GL_TEXTURE0)
            tex = self.texture(image)
            if not self.program.bind() or not self.buffer.bind():
                raise RuntimeError("GL mesh program unavailable")
            try:
                raw = data.tobytes()
                self.buffer.allocate(raw, len(raw))
                tex.bind()
                self.program.setUniformValue("picture", 0)
                self.program.setUniformValue("opacity", float(p.opacity()))
                self.program.enableAttributeArray(self.attribute)
                self.program.setAttributeBuffer(self.attribute, GL_FLOAT, 0, 4, 16)
                gl.glEnable(GL_BLEND)
                gl.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
                gl.glDrawArrays(GL_TRIANGLES, 0, len(data)//4)
                self.count += 1
            finally:
                self.program.disableAttributeArray(self.attribute)
                tex.release()
                self.buffer.release()
                self.program.release()
        finally:
            p.endNativePainting()
