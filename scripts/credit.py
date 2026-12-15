"""Tiny template credit on drawings and documents, also in the file properties (REL-05).

Never on the board or in CSV/Gerber/STEP. The author field stays free for the user.
"""

import io
import re

CREDIT = "TA2DOU d0ukan"
KEYWORDS = f"Template: {CREDIT}"
COLOR = "#A8AEB8"


def stamp_image(path):
    """Small gray credit in the bottom left corner of a PNG; silently skipped without Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        from PIL.PngImagePlugin import PngInfo
    except ImportError:
        return False
    with Image.open(path) as source:
        info = PngInfo()
        info.add_text("Template", CREDIT)
        image = source.convert("RGBA" if "A" in source.getbands() else "RGB")
    size = max(8, image.height // 110)
    try:
        font = ImageFont.load_default(size)  # Pillow 10.1+
    except TypeError:
        font = ImageFont.load_default()
    ImageDraw.Draw(image).text((size // 2, image.height - size * 3 // 2), CREDIT, fill=COLOR, font=font)
    image.save(path, pnginfo=info)
    return True


def update_pdf(data, objects, entries=None):
    """Append objects {number: body} to a PDF as an incremental update; None if it is not a simple one."""
    start = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", data)
    trailer = data.rfind(b"trailer")
    if not start or trailer < 0 or b"/Encrypt" in data[trailer:] or data[int(start.group(1)):][:4] != b"xref":
        return None
    old = re.search(rb"<<(.*)>>", data[trailer:start.start()], re.S).group(1)
    for key, value in {**(entries or {}), b"/Prev": start.group(1)}.items():
        old = re.sub(re.escape(key) + rb"\s+\d+(?:\s+\d+\s+R)?", b"", old) + b" " + key + b" " + value
    data += b"" if data.endswith(b"\n") else b"\n"
    table = b"xref\n0 1\n0000000000 65535 f \n"
    for number, body in sorted(objects.items()):
        table += b"%d 1\n%010d 00000 n \n" % (number, len(data))
        data += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    return data + table + b"trailer\n<<" + old + b" >>\nstartxref\n%d\n%%%%EOF\n" % len(data)


def tag_pdf(data):
    """Add the credit to the PDF keywords; signed, locked or unusual files are returned unchanged."""
    if not data.startswith(b"%PDF") or b"/ByteRange" in data or KEYWORDS.encode() in data:
        return data
    trailer = data[max(0, data.rfind(b"trailer")):]
    number, size = re.search(rb"/Info\s+(\d+)\s+0\s+R", trailer), re.search(rb"/Size\s+(\d+)", trailer)
    bodies = re.findall(rb"(?<!\d)" + number.group(1) + rb" 0 obj\s*<<(.*?)>>\s*endobj", data, re.S) if number else []
    if size and (bodies or not number):
        info, word = bodies[-1] if bodies else b"", KEYWORDS.encode()
        if b"/Keywords" not in info:
            new = int(number.group(1)) if number else int(size.group(1))
            entries = {} if number else {b"/Info": b"%d 0 R" % new, b"/Size": b"%d" % (new + 1)}
            result = update_pdf(data, {new: b"<<" + info + b" /Keywords (" + word + b") >>"}, entries)
            if result:
                return result
    try:
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return data
        writer = PdfWriter(clone_from=reader)
        words = (reader.metadata or {}).get("/Keywords")
        if words and all(part in words for part in CREDIT.split()):
            return data
        writer.add_metadata({"/Keywords": f"{words}; {KEYWORDS}" if words else KEYWORDS})
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception:  # the credit must never stop an export
        return data


def tag_pdf_file(path):
    data = path.read_bytes()
    tagged = tag_pdf(data)
    if tagged != data:
        path.write_bytes(tagged)
