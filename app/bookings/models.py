from django.conf import settings
from django.db import models
from django.utils import timezone

class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Menunggu pembayaran"
        PAID = "paid", "Lunas"
        CANCELLED = "cancelled", "Dibatalkan"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings"
    )
    event = models.ForeignKey(
        "events.Event", on_delete=models.PROTECT, related_name="bookings"
    )
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=0)
    total_price = models.DecimalField(max_digits=14, decimal_places=0)
    booking_code = models.CharField(max_length=20, unique=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1), name="booking_quantity_gte_1"
            )
        ]

    @property
    def is_expired(self):
        return bool(
            self.status == self.Status.PENDING
            and self.expires_at
            and self.expires_at <= timezone.now()
        )

    def __str__(self):
        return f"{self.booking_code} ({self.get_status_display()})"