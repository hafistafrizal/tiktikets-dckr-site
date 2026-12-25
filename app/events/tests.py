from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import Category, Event


def make_event(capacity=10, price=100000, days=7, title="Event Uji", **kwargs):
    category, _ = Category.objects.get_or_create(name="Konser")
    return Event.objects.create(
        category=category,
        title=title,
        location="Surabaya",
        event_date=timezone.now() + timedelta(days=days),
        price=price,
        capacity=capacity,
        **kwargs,
    )


class EventModelTests(TestCase):
    def test_quota_equals_capacity_on_create(self):
        self.assertEqual(make_event(capacity=25).quota, 25)

    def test_slug_is_unique_for_same_title(self):
        a = make_event(title="Konser Sama")
        b = make_event(title="Konser Sama")
        self.assertNotEqual(a.slug, b.slug)

    def test_capacity_change_adjusts_quota_by_difference(self):
        event = make_event(capacity=100)
        Event.objects.filter(pk=event.pk).update(quota=98)  # 2 tiket sudah terpesan
        event.refresh_from_db()

        event.capacity = 50
        event.save()
        event.refresh_from_db()
        self.assertEqual(event.quota, 48)

    def test_capacity_below_booked_is_rejected(self):
        event = make_event(capacity=100)
        Event.objects.filter(pk=event.pk).update(quota=98)
        event.refresh_from_db()

        event.capacity = 1  # lebih kecil dari 2 tiket yang sudah terpesan
        with self.assertRaises(ValidationError):
            event.full_clean()