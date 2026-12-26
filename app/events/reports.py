import csv

from django.db.models import DecimalField, F, IntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from bookings.models import Booking

from .models import Event

INT = IntegerField()
MONEY = DecimalField(max_digits=14, decimal_places=0)

# Excel berbahasa Indonesia memakai titik koma sebagai pemisah kolom.
# Ubah ke "," jika Anda membuka file di Google Sheets atau Excel berbahasa Inggris.
CSV_DELIMITER = ";"

# Sel yang diawali karakter ini dibaca Excel sebagai rumus (CSV injection).
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

HEADER = [
    "ID", "Judul", "Kategori", "Jadwal", "Lokasi", "Status", "Harga",
    "Kapasitas", "Sisa kuota", "Tiket terjual (lunas)", "Pendapatan (lunas)",
    "Tiket menunggu", "Tiket dibatalkan", "Keterisian (%)",
]


def _total(field, status, output):
    return Coalesce(
        Sum(field, filter=Q(bookings__status=status)),
        Value(0),
        output_field=output,
    )


def event_sales(category="", q="", scope=""):
    """Satu baris per event, lengkap dengan angka penjualan dari tabel booking."""
    events = Event.objects.select_related("category")
    if category:
        events = events.filter(category__slug=category)
    if q:
        events = events.filter(Q(title__icontains=q) | Q(location__icontains=q))

    now = timezone.now()
    if scope == "upcoming":
        events = events.filter(event_date__gt=now)
    elif scope == "past":
        events = events.filter(event_date__lte=now)

    return events.annotate(
        paid_tickets=_total("bookings__quantity", Booking.Status.PAID, INT),
        paid_revenue=_total("bookings__total_price", Booking.Status.PAID, MONEY),
        pending_tickets=_total("bookings__quantity", Booking.Status.PENDING, INT),
        cancelled_tickets=_total("bookings__quantity", Booking.Status.CANCELLED, INT),
        held=F("capacity") - F("quota"),  # tiket yang menahan kuota (lunas + menunggu)
    ).order_by("-event_date", "pk")


def totals(rows):
    return {
        "events": len(rows),
        "paid_tickets": sum(r.paid_tickets for r in rows),
        "paid_revenue": sum(r.paid_revenue for r in rows),
        "pending_tickets": sum(r.pending_tickets for r in rows),
    }


def safe_cell(value):
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def write_csv(file_like, rows):
    file_like.write("\ufeff")  # BOM, supaya Excel membaca huruf UTF-8 dengan benar
    writer = csv.writer(file_like, delimiter=CSV_DELIMITER, lineterminator="\r\n")
    writer.writerow(HEADER)
    for e in rows:
        occupancy = round(e.held * 100 / e.capacity) if e.capacity else 0
        writer.writerow([
            e.pk,
            safe_cell(e.title),
            safe_cell(e.category.name),
            timezone.localtime(e.event_date).strftime("%Y-%m-%d %H:%M"),
            safe_cell(e.location),
            "Aktif" if e.is_active else "Nonaktif",
            int(e.price),
            e.capacity,
            e.quota,
            e.paid_tickets,
            int(e.paid_revenue),
            e.pending_tickets,
            e.cancelled_tickets,
            occupancy,
        ])