from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.http import HttpResponse
from django.urls import reverse

from events.models import Event

from .qr import make_qr_svg
from . import services
from .models import Booking


@login_required
def checkout(request, event_id):
    event = get_object_or_404(Event, pk=event_id, is_active=True)

    if request.method == "POST":
        try:
            quantity = int(request.POST.get("quantity", ""))
        except ValueError:
            messages.error(request, "Jumlah tiket tidak valid.")
            return redirect("bookings:checkout", event_id=event_id)

        try:
            booking = services.create_booking(request.user, event_id, quantity)
        except services.BookingError as e:
            messages.error(request, str(e))
            return redirect("bookings:checkout", event_id=event_id)

        messages.success(
            request,
            f"Pemesanan berhasil! Kode booking Anda: {booking.booking_code}.",
        )
        return redirect("bookings:my_tickets")

    # Halaman detail sudah menampilkan alasan (habis / sudah berlangsung)
    if event.event_date <= timezone.now() or event.quota == 0:
        return redirect("events:detail", pk=event_id)

    max_qty = min(services.MAX_PER_BOOKING, event.quota)
    return render(
        request,
        "bookings/checkout.html",
        {"event": event, "quantities": range(1, max_qty + 1)},
    )


@login_required
def my_tickets(request):
    bookings = Booking.objects.filter(user=request.user).select_related(
        "event", "event__category"
    )
    has_pending = any(b.status == Booking.Status.PENDING for b in bookings)
    return render(
        request,
        "bookings/my_tickets.html",
        {"bookings": bookings, "has_pending": has_pending},
    )


@login_required
@require_POST
def cancel(request, pk):
    try:
        services.cancel_own_booking(pk, request.user)
        messages.success(request, "Pesanan dibatalkan.")
    except services.BookingError as e:
        messages.error(request, str(e))
    return redirect("bookings:my_tickets")

@login_required
def ticket_detail(request, pk):
    # Hanya pemilik. Booking milik orang lain menghasilkan 404.
    booking = get_object_or_404(
        Booking.objects.select_related("event", "event__category", "user"),
        pk=pk,
        user=request.user,
    )
    return render(request, "bookings/ticket_detail.html", {"booking": booking})

@login_required
def ticket_qr(request, pk):
    # Hanya pemilik, dan hanya untuk tiket yang sudah lunas.
    booking = get_object_or_404(
        Booking, pk=pk, user=request.user, status=Booking.Status.PAID
    )
    url = request.build_absolute_uri(
        reverse("panel:verify_code", args=[booking.booking_code])
    )
    response = HttpResponse(make_qr_svg(url), content_type="image/svg+xml")
    response["Cache-Control"] = "private, no-store"
    return response