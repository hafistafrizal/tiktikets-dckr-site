from datetime import datetime

from django.utils import timezone
from ninja import Schema


class CategoryOut(Schema):
    id: int
    name: str
    slug: str


class EventListOut(Schema):
    id: int
    title: str
    slug: str
    category: CategoryOut
    location: str
    event_date: datetime
    price: int
    capacity: int
    quota: int
    poster: str
    is_sold_out: bool
    is_past: bool

    @staticmethod
    def resolve_price(obj):
        return int(obj.price)  # Rupiah tanpa desimal, dikirim sebagai angka

    @staticmethod
    def resolve_poster(obj, context):
        src = obj.poster_src
        if src.startswith("/"):  # file upload: jadikan alamat lengkap
            return context["request"].build_absolute_uri(src)
        return src

    @staticmethod
    def resolve_is_sold_out(obj):
        return obj.quota == 0

    @staticmethod
    def resolve_is_past(obj):
        return obj.event_date <= timezone.now()


class EventDetailOut(EventListOut):
    description: str