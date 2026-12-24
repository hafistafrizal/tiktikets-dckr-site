from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from .models import Category, Event

PAGE_SIZE = 12


def home(request):
    events = Event.objects.filter(
        is_active=True, event_date__gt=timezone.now()
    ).select_related("category")

    q = request.GET.get("q", "").strip()
    selected = request.GET.get("category", "").strip()

    if selected:
        events = events.filter(category__slug=selected)
    if q:
        events = events.filter(Q(title__icontains=q) | Q(location__icontains=q))

    page_obj = Paginator(events, PAGE_SIZE).get_page(request.GET.get("page"))

    # Query string tanpa "page", dipakai oleh tombol pagination
    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "home.html",
        {
            "page_obj": page_obj,
            "categories": Category.objects.all(),
            "selected": selected,
            "q": q,
            "querystring": params.urlencode(),
        },
    )


def event_detail(request, pk):
    event = get_object_or_404(
        Event.objects.select_related("category"), pk=pk, is_active=True
    )
    return render(
        request,
        "events/detail.html",
        {"event": event, "is_past": event.event_date <= timezone.now()},
    )