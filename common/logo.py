"""Converts an arbitrary school logo image (png/jpg/gif/webp/svg, any size)
into this app's single canonical web format: RGBA WebP, capped at
CONST.SCHOOL_LOGO_MAX_DIMENSION on its longest side, encoded at
CONST.SCHOOL_LOGO_WEBP_QUALITY. WebP was chosen over PNG after measuring the
actual logo set: most of these are photographic/gradient-heavy crests (not
flat-color vector art), where lossless PNG ran 5-30x larger than WebP at
quality 82 for no visible difference at logo display sizes -- and ~37% of
the set uses real (non-uniform) alpha transparency, which WebP still
supports losslessly even in lossy color mode. Used by both the one-time
logo migration and standalone/notebooks/Load Schools in DB.ipynb's ongoing
logo-scraping cell, so every school.school_id.webp on disk is always
already in this format -- no per-school extension/size bookkeeping needed.
"""

from io import BytesIO

from PIL import Image

from common.const import CONST


def convert_logo_to_webp(image_bytes: bytes, is_svg: bool = False) -> bytes:
    if is_svg:
        # Pillow can't rasterize SVG itself -- svglib/reportlab do the
        # vector-to-raster step (pure-Python + prebuilt pycairo wheel, no
        # system Cairo install required), then Pillow takes over for the
        # resize/format/optimize step shared with every other source format.
        from svglib.svglib import svg2rlg
        from reportlab.graphics import renderPM

        drawing = svg2rlg(BytesIO(image_bytes))
        raster = BytesIO()
        renderPM.drawToFile(drawing, raster, fmt="PNG")
        raster.seek(0)
        img = Image.open(raster)
    else:
        img = Image.open(BytesIO(image_bytes))

    img = img.convert("RGBA")
    if max(img.size) > CONST.SCHOOL_LOGO_MAX_DIMENSION:
        img.thumbnail(
            (CONST.SCHOOL_LOGO_MAX_DIMENSION, CONST.SCHOOL_LOGO_MAX_DIMENSION),
            Image.LANCZOS,
        )

    out = BytesIO()
    img.save(out, format="WEBP", quality=CONST.SCHOOL_LOGO_WEBP_QUALITY, method=6)
    return out.getvalue()


# Small copies for lists. The canonical logo is up to 300px, but lists (meet
# results, standings, the tournament page) show logos at 16-56px; a 300px
# file there is ~14-38KB each, ~1.6MB on a State meet page. Thumbnails are
# THUMBNAIL_SIZE on the longest side (~2.8KB; sharp at 48px on a 2x screen), kept in
# THUMBNAIL_SUBDIR beside the full logos with the same name. Pages fall back
# to the full logo when a thumbnail is missing (a newly added school), so
# rebuilding them is a convenience, not a requirement:
#     python -m common.logo     (from the repo root)
THUMBNAIL_SIZE = 96
THUMBNAIL_SUBDIR = "thumb"


def logo_thumbnail(webp_bytes: bytes, size: int = THUMBNAIL_SIZE) -> bytes:
    """A logo (any format Pillow reads) as a small RGBA WebP."""
    img = Image.open(BytesIO(webp_bytes)).convert("RGBA")
    img.thumbnail((size, size), Image.LANCZOS)
    out = BytesIO()
    img.save(out, format="WEBP", quality=CONST.SCHOOL_LOGO_WEBP_QUALITY, method=6)
    return out.getvalue()


def build_thumbnails(logo_dir: str) -> int:
    """Write (or refresh) a thumbnail for every logo in logo_dir; returns how
    many were written. Skips thumbnails already newer than their logo."""
    import os
    thumb_dir = os.path.join(logo_dir, THUMBNAIL_SUBDIR)
    os.makedirs(thumb_dir, exist_ok=True)
    written = 0
    for name in os.listdir(logo_dir):
        src = os.path.join(logo_dir, name)
        if not (os.path.isfile(src) and name.endswith("." + CONST.SCHOOL_LOGO_EXT)):
            continue
        dst = os.path.join(thumb_dir, name)
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
            continue
        with open(src, "rb") as f:
            data = logo_thumbnail(f.read())
        with open(dst, "wb") as f:
            f.write(data)
        written += 1
    return written


if __name__ == "__main__":
    import os
    logo_dir = os.path.join(CONST.WEB_DIR, "app", "static", CONST.SCHOOL_LOGO_STATIC_SUBDIR)
    print(f"{build_thumbnails(logo_dir)} thumbnails written to {os.path.join(logo_dir, THUMBNAIL_SUBDIR)}")
