---
title: "Blueprint Website Pemesanan Tiket (Konser, Festival, Event, Bioskop)"
subtitle: "Konsep, alur, dan arsitektur backend. Django + PostgreSQL + Docker Compose + Nginx"
lang: id
---

# 0. Instruksi untuk AI Penerus

Dokumen ini adalah **sumber acuan utama** proyek. Baca seluruhnya sebelum menulis kode.

- Kerjakan **per milestone** (bagian 13), satu per satu. Jangan lompat tahap.
- Berikan **isi file lengkap** beserta path-nya, lalu cara menjalankan dan mengujinya.
- Jangan mengganti stack, nama app, nama model, atau URL tanpa meminta persetujuan.
- Jangan menambah fitur di luar Tahap 1 kecuali diminta.
- Jika ada yang ambigu, tanyakan dulu atau tulis asumsi yang dipakai.
- Contoh kode di dokumen ini adalah **referensi yang belum dijalankan**. Uji sebelum dianggap benar.

Penanda **[TAMBAHAN]** berarti usulan pelengkap di luar konsep awal pemilik proyek.

# 1. Ringkasan dan Tujuan

Platform pemesanan tiket untuk konser, festival, event, dan bioskop dalam satu sistem.

- **Kategori tugas:** Layanan pemesanan dan Pengelolaan kegiatan, dengan minimal 3 entitas berelasi (Category, Event, Booking, ditambah User).
- **Prinsip:** MVP sederhana dan modular agar cepat selesai untuk penilaian, tetapi mudah di-deploy ke VPS dan dikembangkan.
- **Frontend Tahap 1:** Django Templates + Tailwind CSS via CDN, tanpa CORS atau JWT.
- **Tahap 2:** REST API (Django Ninja atau DRF) untuk Vue.js atau aplikasi mobile.

**[TAMBAHAN] Asumsi:** bahasa antarmuka Indonesia, mata uang Rupiah, zona waktu `Asia/Jakarta`, `USE_TZ=True`.

## 1.1 Batasan Tahap 1 [TAMBAHAN]

| Masuk Tahap 1 | Ditunda ke Tahap 2 |
|---|---|
| Satu Event = satu jadwal dan satu harga | Banyak jadwal tayang (bioskop) |
| Kuota jumlah tiket | Pemilihan nomor kursi |
| Konfirmasi pembayaran manual oleh admin | Payment gateway |
| Kode booking | E-ticket QR code dan check-in |
| Template Django | REST API, email notifikasi |

Untuk bioskop di Tahap 1, satu jam tayang dibuat sebagai satu Event. Tahap 2 menambahkan model `Schedule`, `TicketType` (VIP/Reguler), dan `Seat`.

# 2. Peran dan Hak Akses

| Aksi | Tamu | User | Admin (`is_staff`) |
|---|---|---|---|
| Lihat katalog dan detail | Ya | Ya | Ya |
| Register dan login | Ya | - | Login |
| Pesan tiket | Tidak | Ya | Ya |
| Lihat tiket | Tidak | Milik sendiri | Semua (di admin panel) |
| Batalkan booking `pending` **[TAMBAHAN]** | Tidak | Milik sendiri | Ya |
| Kelola kategori, event, transaksi | Tidak | Tidak | Ya |

# 3. Alur Sistem

## 3.1 User

1. **Jelajah:** buka `/`, lihat event terbaru, filter kategori, dan cari judul atau lokasi.
2. **Detail:** buka `/events/<id>/` untuk melihat poster, lokasi, jadwal, harga, dan sisa kuota.
3. **Autentikasi:** jika belum login, diarahkan ke login atau register, lalu kembali ke halaman semula (`?next=`).
4. **Checkout:** pilih jumlah tiket. Total = `quantity × price`, **dihitung di server**.
5. **Konfirmasi:** server memvalidasi dan mengunci kuota, membuat Booking `pending` dengan `booking_code` unik, lalu mengarahkan ke Tiket Saya.
6. **Bayar [TAMBAHAN]:** halaman tiket menampilkan instruksi transfer manual dan batas waktu bayar. Admin memverifikasi lalu menandai `paid`.
7. **Riwayat:** user melihat semua tiket dan statusnya.

## 3.2 Admin

1. Login di halaman yang sama (`is_staff=True`).
2. Dashboard `/admin-panel/`: total event, total tiket terjual, total pendapatan. **[TAMBAHAN]** Tiket terjual dan pendapatan **hanya dihitung dari booking `paid`**.
3. CRUD kategori dan event.
4. Kelola transaksi: ubah status sesuai aturan di bagian 3.3.

## 3.3 Aturan Status Booking [TAMBAHAN]

| Dari | Ke | Pemicu | Efek kuota |
|---|---|---|---|
| (baru) | `pending` | Checkout | Berkurang |
| `pending` | `paid` | Admin verifikasi | Tetap |
| `pending` | `cancelled` | User, admin, atau kedaluwarsa | Dikembalikan |
| `paid` | `cancelled` | Admin (refund manual) | Dikembalikan |

`cancelled` bersifat final. Transisi lain ditolak. Ini mencegah kuota dikembalikan dua kali.

Booking `pending` kedaluwarsa setelah **30 menit** (bisa diatur lewat `BOOKING_EXPIRY_MINUTES`). Tanpa aturan ini, kuota bisa habis oleh pesanan yang tidak pernah dibayar.

# 4. Struktur Folder

```text
tiket-app/
├── docker-compose.yml
├── Dockerfile
├── entrypoint.sh              # [TAMBAHAN] migrate + collectstatic
├── .env                       # rahasia, tidak di-push
├── .env.example               # [TAMBAHAN]
├── .gitignore  .dockerignore  # [TAMBAHAN]
├── README.md                  # [TAMBAHAN]
├── requirements.txt
├── nginx/default.conf
└── app/
    ├── manage.py
    ├── config/                # settings, urls, wsgi
    ├── accounts/              # register, login, logout
    ├── events/                # Category, Event, admin panel
    ├── bookings/
    │   ├── models.py  views.py  urls.py
    │   ├── services.py        # [TAMBAHAN] logika kuota dan status
    │   ├── tests.py
    │   └── management/commands/expire_bookings.py   # [TAMBAHAN]
    ├── templates/
    │   ├── base.html  home.html  403.html  404.html  500.html
    │   ├── accounts/          # login, register
    │   ├── events/            # detail, admin_dashboard, admin_event_form,
    │   │                      # admin_event_list, admin_category_*, admin_booking_list
    │   └── bookings/          # checkout, my_tickets
    └── static/
```

# 5. Desain Database

Relasi: `Category 1—N Event 1—N Booking N—1 User`

## 5.1 User (bawaan `auth_user`)

`id`, `username`, `email`, `password`, `is_staff`. Gunakan model bawaan Django. Email wajib diisi saat register.

## 5.2 Category

| Field | Tipe | Catatan |
|---|---|---|
| `name` | CharField, unique | Konser, Festival, Event, Bioskop |
| `slug` | SlugField, unique | Otomatis dari nama |

## 5.3 Event

| Field | Tipe | Catatan |
|---|---|---|
| `category` | FK Category, `PROTECT` | Kategori berisi event tidak bisa dihapus |
| `title`, `slug` | CharField, SlugField | Slug unik |
| `description` | TextField | |
| `location` | CharField | |
| `event_date` | DateTimeField | |
| `price` | Decimal(12,0) | Tidak boleh negatif |
| `capacity` **[TAMBAHAN]** | PositiveInteger | Total tiket yang disediakan |
| `quota` | PositiveInteger | **Sisa** tiket. Saat dibuat = `capacity` |
| `poster` **[TAMBAHAN]** | ImageField, opsional | Upload ke `media/posters/` |
| `poster_url` | URLField, opsional | Dipakai jika tidak ada upload |
| `is_active` | Boolean | Nonaktif = disembunyikan |
| `created_at`, `updated_at` | DateTime | |

Saat admin mengubah `capacity`, sesuaikan `quota` dengan selisihnya di dalam transaksi terkunci. Form tidak boleh menimpa `quota` secara langsung. Kapasitas tidak boleh lebih kecil dari tiket yang sudah dipesan.

## 5.4 Booking

| Field | Tipe | Catatan |
|---|---|---|
| `user` | FK User, `PROTECT` | |
| `event` | FK Event, `PROTECT` | Event yang punya booking tidak dihapus, cukup dinonaktifkan |
| `quantity` | PositiveInteger | 1 sampai 5 per booking **[TAMBAHAN]** |
| `unit_price` **[TAMBAHAN]** | Decimal(12,0) | Harga saat dibeli |
| `total_price` | Decimal(14,0) | `unit_price × quantity` |
| `booking_code` | CharField, unique | `TKT-` + 10 karakter acak |
| `status` | choices | `pending`, `paid`, `cancelled` |
| `created_at` | DateTime | |
| `expires_at`, `paid_at`, `cancelled_at` **[TAMBAHAN]** | DateTime, nullable | |

# 6. Logika Bisnis Penting

Kode awal sudah benar memakai `transaction.atomic()` dan `select_for_update()`. Yang perlu diperbaiki:

- **Jumlah negatif** akan menambah kuota dan lolos dari pengecekan `quota < quantity`.
- Input bukan angka membuat error 500.
- Belum ada `@login_required`.
- Event nonaktif atau sudah lewat masih bisa dipesan.
- Event yang tidak ada seharusnya menghasilkan 404.
- Pembatalan juga harus memakai transaksi dan penguncian.

Semua perubahan kuota wajib lewat `bookings/services.py`:

```python
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from events.models import Event
from .models import Booking

MAX_PER_BOOKING = 5


class BookingError(Exception):
    pass


@transaction.atomic
def create_booking(user, event_id, quantity):
    if not 1 <= quantity <= MAX_PER_BOOKING:
        raise BookingError("Jumlah tiket harus 1 sampai 5.")
    event = get_object_or_404(
        Event.objects.select_for_update(), pk=event_id, is_active=True
    )
    if event.event_date <= timezone.now():
        raise BookingError("Event sudah berlangsung.")
    if event.quota < quantity:
        raise BookingError("Sisa kuota tidak mencukupi.")

    event.quota -= quantity
    event.save(update_fields=["quota", "updated_at"])
    return Booking.objects.create(
        user=user,
        event=event,
        quantity=quantity,
        unit_price=event.price,
        total_price=event.price * quantity,
        booking_code=f"TKT-{uuid.uuid4().hex[:10].upper()}",
        status="pending",
        expires_at=timezone.now()
        + timedelta(minutes=settings.BOOKING_EXPIRY_MINUTES),
    )


@transaction.atomic
def change_status(booking_id, new_status):
    allowed = {"pending": {"paid", "cancelled"}, "paid": {"cancelled"}}
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if new_status not in allowed.get(booking.status, set()):
        raise BookingError("Perubahan status tidak diizinkan.")
    if (new_status == "paid" and booking.expires_at
            and booking.expires_at <= timezone.now()):
        raise BookingError("Booking sudah kedaluwarsa.")

    if new_status == "cancelled":
        event = Event.objects.select_for_update().get(pk=booking.event_id)
        event.quota += booking.quantity
        event.save(update_fields=["quota", "updated_at"])
        booking.cancelled_at = timezone.now()
    else:
        booking.paid_at = timezone.now()
    booking.status = new_status
    booking.save()
    return booking
```

View hanya membaca input (tangani `ValueError`), memanggil service, lalu menampilkan pesan.

Perintah `expire_bookings` mencari booking `pending` dengan `expires_at` yang sudah lewat, lalu memanggil `change_status(id, "cancelled")`. Jalankan tiap 5 menit lewat cron di VPS:

```bash
*/5 * * * * cd /path/tiket-app && docker compose exec -T app python manage.py expire_bookings
```

# 7. Daftar URL

| Method | URL | Fungsi | Akses |
|---|---|---|---|
| GET | `/` | Katalog, `?category=<slug>&q=&page=` | Publik |
| GET | `/events/<id>/` | Detail event | Publik |
| GET, POST | `/accounts/login/`, `/accounts/register/` | Autentikasi | Publik |
| POST | `/accounts/logout/` | Logout | User |
| GET, POST | `/bookings/checkout/<event_id>/` | Checkout | User |
| GET | `/bookings/my-tickets/` | Riwayat tiket | User |
| POST | `/bookings/<id>/cancel/` **[TAMBAHAN]** | Batalkan `pending` milik sendiri | User |
| GET | `/admin-panel/` | Dashboard | Admin |
| GET | `/admin-panel/events/` **[TAMBAHAN]** | Daftar event | Admin |
| GET, POST | `/admin-panel/events/create/` | Tambah event | Admin |
| GET, POST | `/admin-panel/events/<id>/edit/` | Edit event | Admin |
| POST | `/admin-panel/events/<id>/delete/` | Hapus, atau nonaktifkan jika ada booking | Admin |
| GET | `/admin-panel/categories/` **[TAMBAHAN]** | Daftar kategori | Admin |
| GET, POST | `/admin-panel/categories/create/`, `/<id>/edit/` **[TAMBAHAN]** | Form kategori | Admin |
| POST | `/admin-panel/categories/<id>/delete/` **[TAMBAHAN]** | Hapus kategori kosong | Admin |
| GET | `/admin-panel/bookings/` | Daftar transaksi, filter status | Admin |
| POST | `/admin-panel/bookings/<id>/status/` | Ubah status | Admin |

Namespace: `accounts`, `events`, `bookings`. `/django-admin/` boleh diaktifkan sebagai cadangan.

# 8. Halaman dan UI [TAMBAHAN]

- Mobile-first. Navbar berubah sesuai status login dan peran.
- Katalog berupa kartu: poster, judul, kategori, tanggal, lokasi, harga, label "Habis".
- Pagination 12 event per halaman.
- Pesan sukses dan error memakai Django messages.
- Harga berformat `Rp150.000`.
- Tombol submit dinonaktifkan setelah diklik agar tidak terkirim dua kali.
- Sediakan tampilan kosong, misalnya "Belum ada tiket".

Tailwind CDN cukup untuk penilaian. Untuk produksi serius, ganti dengan CSS hasil build.

# 9. Keamanan [TAMBAHAN]

- CSRF token di semua form POST.
- Halaman admin memakai pengecekan `is_staff` di **setiap view**, bukan hanya menyembunyikan menu.
- Query tiket user selalu difilter `user=request.user`.
- `DEBUG=False` di server. `SECRET_KEY` dan password hanya di `.env`.
- Atur `ALLOWED_HOSTS` dan `CSRF_TRUSTED_ORIGINS`.
- Batasi upload poster (maksimal 2 MB, format gambar).
- Setelah ada domain, pasang HTTPS (Let's Encrypt), buka port 443, aktifkan secure cookies.
- Pertimbangkan rate limit pada login.

# 10. Docker Compose dan Nginx

`requirements.txt`:

```text
Django>=5.2,<5.3
psycopg[binary]>=3.2,<4
gunicorn
pillow
```

`Dockerfile`:

```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ .
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
```

`entrypoint.sh` (gunakan akhir baris LF, bukan CRLF):

```sh
#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
```

`docker-compose.yml`:

```yaml
services:
  db:
    image: postgres:16-alpine
    env_file: .env
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s
      retries: 10
    restart: unless-stopped

  app:
    build: .
    env_file: .env
    depends_on:
      db:
        condition: service_healthy
    volumes:
      - static_data:/app/staticfiles
      - media_data:/app/media
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
    volumes:
      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro
      - static_data:/static:ro
      - media_data:/media:ro
    depends_on:
      - app
    restart: unless-stopped

volumes:
  postgres_data:
  static_data:
  media_data:
```

`nginx/default.conf`:

```nginx
server {
    listen 80;
    client_max_body_size 3M;

    location /static/ { alias /static/; }
    location /media/  { alias /media/; }

    location / {
        proxy_pass http://app:8000;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

`.env.example`:

```ini
SECRET_KEY=ganti-dengan-string-acak-panjang
DEBUG=False
ALLOWED_HOSTS=localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=http://localhost
POSTGRES_DB=tiket
POSTGRES_USER=tiket
POSTGRES_PASSWORD=ganti-password
POSTGRES_HOST=db
POSTGRES_PORT=5432
BOOKING_EXPIRY_MINUTES=30
```

Di `settings.py`: baca variabel di atas (`DEBUG` dan angka harus dikonversi dari string), `STATIC_ROOT=BASE_DIR/"staticfiles"`, `MEDIA_ROOT=BASE_DIR/"media"`, `STATIC_URL="/static/"`, `MEDIA_URL="/media/"`.

Menjalankan:

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec app python manage.py createsuperuser
```

**Backup database:**

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

# 11. Data Awal [TAMBAHAN]

Buat perintah `seed_data` yang aman dijalankan berulang: 4 kategori dan minimal 2 event contoh per kategori dengan tanggal di masa depan.

# 12. Pengujian [TAMBAHAN]

- Booking berhasil mengurangi kuota dan menghitung total dengan benar.
- Jumlah 0, negatif, teks, atau lebih dari 5 ditolak.
- Kuota kurang, event nonaktif, atau event lewat ditolak.
- Pembatalan mengembalikan kuota **tepat satu kali**.
- Booking kedaluwarsa otomatis dibatalkan.
- User tidak bisa membatalkan booking orang lain. Non-admin tidak bisa membuka `/admin-panel/`.
- Dua pembelian bersamaan untuk 1 tiket terakhir: hanya satu berhasil (`TransactionTestCase` di PostgreSQL).

```bash
docker compose exec app python manage.py test
```

Catatan: user database bawaan dari image PostgreSQL di atas bisa membuat database test.

# 13. Milestone Pengerjaan

| No | Pekerjaan | Selesai jika |
|---|---|---|
| 1 | Setup proyek, Docker, PostgreSQL, Nginx | Halaman awal tampil di `http://localhost` |
| 2 | Model, migrasi, Django admin, seed | Data contoh tersimpan |
| 3 | Register, login, logout | Alur `?next=` berjalan |
| 4 | Katalog, filter, pencarian, detail | Tampil baik di HP dan desktop |
| 5 | Checkout, tiket saya, pembatalan | Kuota selalu konsisten |
| 6 | Admin panel dan statistik | CRUD dan ubah status berjalan |
| 7 | Kedaluwarsa otomatis dan tes | Semua tes lulus |
| 8 | README dan deploy VPS | Bisa diakses publik |

## 13.1 Ide Tahap 2

Payment gateway (misalnya Midtrans atau Xendit), e-ticket QR dan check-in, email notifikasi, jadwal dan kursi bioskop, tipe tiket, kode promo, laporan penjualan, REST API.

# 14. Template Prompt

> Saya melampirkan blueprint proyek website pemesanan tiket. Baca seluruhnya dan ikuti bagian 0. Kerjakan **Milestone [nomor]** saja. Berikan isi lengkap setiap file beserta path-nya, lalu cara menjalankan dan mengujinya. Kondisi proyek saat ini: [kosong / jelaskan yang sudah selesai]. Jika ada error: [tempel pesan error].

Saat berpindah sesi atau AI, lampirkan juga kode yang sudah ada, karena AI penerus tidak tahu hasil sebelumnya.
