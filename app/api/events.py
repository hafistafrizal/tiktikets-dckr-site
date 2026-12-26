from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router
from ninja.pagination import PageNumberPagination, paginate

from events.models import Category, Event

from .schemas import CategoryOut, EventDetailOut, EventListOut

categories_router = Router(tags=["Kategori"])
events_router = Router(tags=["Event"])


@categories_router.get("", response=list[CategoryOut], summary="Daftar kategori")
def list_categories(request):
    """Semua kategori event, diurutkan menurut nama."""
    return Category.objects.order_by("name")


@events_router.get("", response=list[EventListOut], summary="Daftar event")
@paginate(PageNumberPagination, page_size=12)
def list_events(request, category: str = "", q: str = ""):
    """Event aktif yang belum berlangsung, urut dari jadwal terdekat.

    - `category`: slug kategori, misalnya `konser`
    - `q`: kata kunci pada judul atau lokasi
    - `page` dan `page_size`: nomor halaman dan jumlah item per halaman
    """
    events = Event.objects.filter(
        is_active=True, event_date__gt=timezone.now()
    ).select_related("category")

    category = category.strip()
    q = q.strip()
    if category:
        events = events.filter(category__slug=category)
    if q:
        events = events.filter(Q(title__icontains=q) | Q(location__icontains=q))
    return events


@events_router.get("/{event_id}", response=EventDetailOut, summary="Detail event")
def event_detail(request, event_id: int):
    """Detail satu event aktif. Event yang sudah lewat tetap bisa dibuka (`is_past: true`)."""
    return get_object_or_404(
        Event.objects.select_related("category"), pk=event_id, is_active=True
    )