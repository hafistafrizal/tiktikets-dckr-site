from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import staff_required
from django.utils import timezone

from . import services
from .models import Booking


@staff_required
def booking_list(request):
    bookings = Booking.objects.select_related("user", "event")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()

    if status in Booking.Status.values:
        bookings = bookings.filter(status=status)
    else:
        status = ""
    if q:
        bookings = bookings.filter(
            Q(booking_code__icontains=q)
            | Q(user__username__icontains=q)
            | Q(event__title__icontains=q)
        )

    page_obj = Paginator(bookings, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "bookings/admin_booking_list.html",
        {
            "page_obj": page_obj,
            "q": q,
            "status": status,
            "statuses": Booking.Status.choices,
            "querystring": params.urlencode(),
        },
    )


@staff_required
@require_POST
def booking_status(request, pk):
    new_status = request.POST.get("status", "")
    next_url = request.POST.get("next", "")

    if new_status not in (Booking.Status.PAID, Booking.Status.CANCELLED):
        messages.error(request, "Status tidak valid.")
    else:
        try:
            booking = services.change_status(pk, new_status)
            messages.success(
                request,
                f"Status {booking.booking_code} diubah menjadi {booking.get_status_display()}.",
            )
        except services.BookingError as e:
            messages.error(request, str(e))

    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("panel:booking_list")

@staff_required
def verify_ticket(request, code=None):
    code = (code or request.GET.get("code", "")).strip().upper()
    booking = None
    if code:
        booking = (
            Booking.objects.select_related("event", "user")
            .filter(booking_code=code)
            .first()
        )
    return render(
        request,
        "bookings/admin_verify.html",
        {
            "code": code,
            "searched": bool(code),
            "booking": booking,
            "event_past": bool(booking and booking.event.event_date <= timezone.now()),
        },
    )
