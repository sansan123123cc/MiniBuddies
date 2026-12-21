"""Named viewpoints reuse the first keyed pose of an ordinary editable rig clip."""

from PyQt5.QtCore import QRect

from minibuddies.behaviors.catalog import EXPRESSIONS


def picture(images, item):
    """Uniform cells on one PNG let expressions share the existing pack image budget."""
    image = images[item["part"]]
    if "tile" not in item:
        return image
    cols, rows, i = item["tile"]
    x, y = i % cols, i // cols
    width, height = image.width(), image.height()
    if width < cols or height < rows:
        raise ValueError("표정 칸보다 시트가 작아요.")
    x0, y0 = x * width // cols, y * height // rows
    return image.copy(QRect(x0, y0, (x + 1) * width // cols - x0, (y + 1) * height // rows - y0))


def tile_parts(images, art):
    """Resolve tiles once per rig. The user's source descriptors are never modified."""
    resolved = {}
    for name, item in art.items():
        if "tile" in item:
            key = (item["part"], *item["tile"])
            if key not in images:
                images[key] = picture(images, item)
            item = {**item, "part": key}
        resolved[name] = item
    return resolved


def view_profile(profile, name):
    # A mismatched expression would turn the head back into a different view.
    # Hands and props stay attached across all views.
    shared = {k: v for k, v in profile.get("art", {}).items() if k not in EXPRESSIONS}
    view = profile.get("views", {}).get(name, {})
    return {**profile, "art": {**shared, **view.get("art", {})}, "mouth": view.get("mouth")}


def view_bones(renderer, name):
    """Copy transforms and images only. Motion controllers are not run on a bind pose."""
    pose = renderer.key_poses(renderer.clips[name], 0)
    return [{**b, **pose[k]} for k, b in renderer.bones.items()]
