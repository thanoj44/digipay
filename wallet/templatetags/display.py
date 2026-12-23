import base64
from decimal import Decimal

import qrcode
from django import template
from qrcode.image.svg import SvgPathImage

register = template.Library()


@register.filter
def rupees(value):
    return f"₹{Decimal(value) / 100:,.2f}"


@register.filter
def qr(card):
    image = qrcode.make(str(card), image_factory=SvgPathImage)
    return "data:image/svg+xml;base64," + base64.b64encode(image.to_string()).decode()
