from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings import services
from bookings.models import Booking


class Command(BaseCommand):
    help = "Membatalkan booking pending yang melewati batas waktu bayar dan mengembalikan kuota."

    def handle(self, *args, **options):
        ids = list(
            Booking.objects.filter(
                status=Booking.Status.PENDING, expires_at__lte=timezone.now()
            ).values_list("pk", flat=True)
        )
        cancelled = sum(1 for pk in ids if services.expire_booking(pk))
        self.stdout.write(
            self.style.SUCCESS(f"{cancelled} booking kedaluwarsa dibatalkan.")
        )