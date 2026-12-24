from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import Category, Event

CATEGORIES = ["Konser", "Festival", "Event", "Bioskop"]

# (kategori, judul, lokasi, hari dari sekarang, harga, kapasitas)
EVENTS = [
    ("Konser", "Malam Musik Surabaya", "Gedung Grahadi, Surabaya", 30, 250000, 200),
    ("Konser", "Konser Akustik Senja", "Taman Budaya, Malang", 45, 150000, 120),
    ("Festival", "Festival Kuliner Nusantara", "Alun-alun Kediri", 20, 50000, 500),
    ("Festival", "Festival Layang-layang", "Pantai Kenjeran, Surabaya", 60, 25000, 800),
    ("Event", "Workshop Fotografi", "Co-working Space, Jombang", 14, 100000, 40),
    ("Event", "Seminar Startup Digital", "Aula Kampus, Nganjuk", 25, 75000, 150),
    ("Bioskop", "Nobar Film Indonesia - Studio 1", "Cinema XX, Kertosono", 7, 40000, 80),
    ("Bioskop", "Nobar Film Keluarga - Studio 2", "Cinema XX, Kertosono", 10, 35000, 60),
]


class Command(BaseCommand):
    help = "Mengisi data kategori dan event contoh (aman dijalankan berulang)."

    def handle(self, *args, **options):
        cats = {}
        for name in CATEGORIES:
            cats[name], _ = Category.objects.get_or_create(name=name)

        created = 0
        for cat, title, location, days, price, capacity in EVENTS:
            _, was_created = Event.objects.get_or_create(
                title=title,
                defaults={
                    "category": cats[cat],
                    "location": location,
                    "description": f"Deskripsi contoh untuk {title}.",
                    "event_date": timezone.now() + timedelta(days=days),
                    "price": price,
                    "capacity": capacity,
                },
            )
            created += was_created

        self.stdout.write(self.style.SUCCESS(f"Selesai. {created} event baru dibuat."))