import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from events.models import Event

from .models import Booking
from .notifications import notify_after_commit

MAX_PER_BOOKING = 5

ALLOWED_TRANSITIONS = {
    Booking.Status.PENDING: {Booking.Status.PAID, Booking.Status.CANCELLED},
    Booking.Status.PAID: {Booking.Status.CANCELLED},
}


class BookingError(Exception):
    """Kesalahan aturan bisnis. Pesannya aman ditampilkan ke pengguna."""


@transaction.atomic
def create_booking(user, event_id, quantity):
    if not 1 <= quantity <= MAX_PER_BOOKING:
        raise BookingError(f"Jumlah tiket harus antara 1 dan {MAX_PER_BOOKING}.")

    # Kunci baris event: pembeli lain menunggu sampai transaksi ini selesai.
    event = get_object_or_404(
        Event.objects.select_for_update(), pk=event_id, is_active=True
    )

    if event.event_date <= timezone.now():
        raise BookingError("Event ini sudah berlangsung.")
    if event.quota < quantity:
        raise BookingError("Maaf, sisa kuota tidak mencukupi.")

    event.quota -= quantity
    event.save(update_fields=["quota", "updated_at"])

    booking = Booking.objects.create(
        user=user,
        event=event,
        quantity=quantity,
        unit_price=event.price,
        total_price=event.price * quantity,
        booking_code=f"TKT-{uuid.uuid4().hex[:10].upper()}",
        status=Booking.Status.PENDING,
        expires_at=timezone.now() + timedelta(minutes=settings.BOOKING_EXPIRY_MINUTES),
    )
    notify_after_commit(booking, "created")
    return booking


def _apply_status(booking, new_status):
    """Wajib dipanggil di dalam transaksi, dengan booking yang sudah dikunci."""
    if new_status not in ALLOWED_TRANSITIONS.get(booking.status, set()):
        raise BookingError("Perubahan status tidak diizinkan.")

    if new_status == Booking.Status.PAID:
        if booking.is_expired:
            raise BookingError("Booking sudah kedaluwarsa.")
        booking.paid_at = timezone.now()

    if new_status == Booking.Status.CANCELLED:
        event = Event.objects.select_for_update().get(pk=booking.event_id)
        event.quota += booking.quantity
        event.save(update_fields=["quota", "updated_at"])
        booking.cancelled_at = timezone.now()

    booking.status = new_status
    booking.save()
    notify_after_commit(
        booking, "paid" if new_status == Booking.Status.PAID else "cancelled"
    )
    return booking


@transaction.atomic
def change_status(booking_id, new_status):
    """Dipakai admin (Milestone 6) dan perintah kedaluwarsa (Milestone 7)."""
    try:
        booking = Booking.objects.select_for_update().get(pk=booking_id)
    except Booking.DoesNotExist:
        raise BookingError("Booking tidak ditemukan.")
    return _apply_status(booking, new_status)


@transaction.atomic
def cancel_own_booking(booking_id, user):
    """Pembatalan oleh pemilik. Hanya untuk booking yang masih pending."""
    booking = (
        Booking.objects.select_for_update().filter(pk=booking_id, user=user).first()
    )
    if booking is None:
        raise BookingError("Booking tidak ditemukan.")
    if booking.status != Booking.Status.PENDING:
        raise BookingError(
            "Hanya pesanan yang menunggu pembayaran yang bisa dibatalkan."
        )
    return _apply_status(booking, Booking.Status.CANCELLED)

@transaction.atomic
def expire_booking(booking_id):
    """Batalkan satu booking pending yang sudah lewat batas waktu.

    Mengembalikan True jika dibatalkan. False jika booking tidak ada,
    belum kedaluwarsa, atau statusnya sudah berubah (misalnya baru dibatalkan user).
    Status dicek ulang setelah baris dikunci, jadi aman dari kondisi balapan.
    """
    booking = Booking.objects.select_for_update().filter(pk=booking_id).first()
    if booking is None or not booking.is_expired:
        return False
    _apply_status(booking, Booking.Status.CANCELLED)
    return True