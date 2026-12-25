from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import staff_required
from bookings.models import Booking

from .forms import CategoryForm, EventForm
from .models import Category, Event


@staff_required
def dashboard(request):
    now = timezone.now()
    paid = Booking.objects.filter(status=Booking.Status.PAID).aggregate(
        tickets=Sum("quantity"), revenue=Sum("total_price")
    )
    context = {
        "total_events": Event.objects.count(),
        "upcoming_events": Event.objects.filter(is_active=True, event_date__gt=now).count(),
        "tickets_sold": paid["tickets"] or 0,
        "revenue": paid["revenue"] or 0,
        "pending_count": Booking.objects.filter(status=Booking.Status.PENDING).count(),
        "recent_bookings": Booking.objects.select_related("user", "event")[:8],
        "low_stock": Event.objects.filter(
            is_active=True, event_date__gt=now, quota__lte=10
        ).order_by("quota")[:5],
    }
    return render(request, "events/admin_dashboard.html", context)


# ---------- Event ----------

@staff_required
def event_list(request):
    events = (
        Event.objects.select_related("category")
        .annotate(sold=F("capacity") - F("quota"))
        .order_by("-event_date")
    )
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    status = request.GET.get("status", "").strip()

    if q:
        events = events.filter(Q(title__icontains=q) | Q(location__icontains=q))
    if category:
        events = events.filter(category__slug=category)
    if status == "active":
        events = events.filter(is_active=True)
    elif status == "inactive":
        events = events.filter(is_active=False)

    page_obj = Paginator(events, 15).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "events/admin_event_list.html",
        {
            "page_obj": page_obj,
            "categories": Category.objects.all(),
            "q": q,
            "category": category,
            "status": status,
            "querystring": params.urlencode(),
        },
    )


@staff_required
def event_create(request):
    if request.method == "POST":
        form = EventForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Event berhasil ditambahkan.")
            return redirect("panel:event_list")
    else:
        form = EventForm()
    return render(request, "events/admin_event_form.html", {"form": form, "event": None})


@staff_required
def event_edit(request, pk):
    if request.method == "POST":
        # Kunci baris event selama form diproses, supaya kuota yang baru saja
        # berubah akibat pembelian tidak tertimpa oleh data lama.
        with transaction.atomic():
            event = get_object_or_404(Event.objects.select_for_update(), pk=pk)
            form = EventForm(request.POST, request.FILES, instance=event)
            if form.is_valid():
                form.save()
                messages.success(request, "Event berhasil diperbarui.")
                return redirect("panel:event_list")
    else:
        event = get_object_or_404(Event, pk=pk)
        form = EventForm(instance=event)
    return render(request, "events/admin_event_form.html", {"form": form, "event": event})


@staff_required
@require_POST
def event_delete(request, pk):
    with transaction.atomic():
        event = get_object_or_404(Event.objects.select_for_update(), pk=pk)
        if event.bookings.exists():
            event.is_active = False
            event.save(update_fields=["is_active", "updated_at"])
            messages.success(
                request,
                "Event sudah memiliki pesanan, jadi dinonaktifkan dan tidak dihapus.",
            )
        else:
            event.delete()
            messages.success(request, "Event dihapus.")
    return redirect("panel:event_list")


# ---------- Kategori ----------

@staff_required
def category_list(request):
    categories = Category.objects.annotate(event_count=Count("events"))
    return render(request, "events/admin_category_list.html", {"categories": categories})


@staff_required
def category_create(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Kategori ditambahkan.")
        return redirect("panel:category_list")
    return render(request, "events/admin_category_form.html", {"form": form, "category": None})


@staff_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Kategori diperbarui.")
        return redirect("panel:category_list")
    return render(request, "events/admin_category_form.html", {"form": form, "category": category})


@staff_required
@require_POST
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if category.events.exists():
        messages.error(request, "Kategori masih dipakai event, jadi tidak bisa dihapus.")
    else:
        try:
            category.delete()
            messages.success(request, "Kategori dihapus.")
        except ProtectedError:
            messages.error(request, "Kategori masih dipakai event, jadi tidak bisa dihapus.")
    return redirect("panel:category_list")