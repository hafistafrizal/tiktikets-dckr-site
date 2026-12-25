from django import template

register = template.Library()


@register.filter
def rupiah(value):
    """150000 -> Rp150.000, 0 -> Gratis"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return value
    if number == 0:
        return "Gratis"
    return "Rp" + f"{number:,}".replace(",", ".")