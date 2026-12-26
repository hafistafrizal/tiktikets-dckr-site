import io

import qrcode
from qrcode.image.svg import SvgPathImage


def make_qr_svg(data):
    """Menghasilkan QR code sebagai SVG (bytes), tanpa butuh Pillow."""
    img = qrcode.make(data, image_factory=SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue()