"""Tiny template credit on drawings and documents (REL-05); never on the board or in CSV/Gerber/STEP."""

CREDIT = "TA2DOU d0ukan"
COLOR = "#A8AEB8"


def stamp_image(path):
    """Small gray credit in the bottom left corner of a PNG; silently skipped without Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    with Image.open(path) as source:
        image = source.convert("RGBA" if "A" in source.getbands() else "RGB")
    size = max(8, image.height // 110)
    try:
        font = ImageFont.load_default(size)  # Pillow 10.1+
    except TypeError:
        font = ImageFont.load_default()
    ImageDraw.Draw(image).text((size // 2, image.height - size * 3 // 2), CREDIT, fill=COLOR, font=font)
    image.save(path)
    return True
