# TiketKu: Website Pemesanan Tiket

Platform pemesanan tiket konser, festival, event, dan bioskop dalam satu sistem.
Dibuat dengan Django, PostgreSQL, Docker Compose, dan Nginx.

Kategori tugas: **Layanan pemesanan dan pengelolaan kegiatan**.
Entitas berelasi: `User`, `Category`, `Event`, `Booking`.

## Fitur

**Pengunjung**

- Katalog event dengan filter kategori, pencarian, dan pagination
- Detail event: jadwal, lokasi, harga, sisa kuota
- Register, login, logout
- Checkout, kode booking unik, riwayat tiket, pembatalan pesanan

**Admin** (`/admin-panel/`)

- Dashboard: total event, tiket terjual, pendapatan, transaksi menunggu
- CRUD kategori dan event (termasuk upload poster)
- Kelola transaksi: tandai lunas atau batalkan

## Aturan Bisnis

- Kuota dikunci dengan `transaction.atomic()` dan `select_for_update()`, sehingga
  tiket tidak bisa terjual melebihi kuota walau dipesan bersamaan.
- Status booking: `pending` -> `paid` / `cancelled`; `paid` -> `cancelled`. `cancelled` final.
- Pembatalan mengembalikan kuota tepat satu kali.
- Booking `pending` kedaluwarsa setelah 30 menit dan dibatalkan otomatis
  (`manage.py expire_bookings`).
- Pendapatan dan tiket terjual hanya dihitung dari booking `paid`.
- Harga disimpan di booking (`unit_price`), jadi perubahan harga event tidak
  memengaruhi pesanan lama.
- Semua logika kuota ada di `app/bookings/services.py`.

## Menjalankan (Docker)

Prasyarat: Docker Desktop.

```bash
cp .env.example .env        # lalu isi SECRET_KEY dan POSTGRES_PASSWORD
docker compose up -d --build
docker compose exec app python manage.py createsuperuser
docker compose exec app python manage.py seed_data   # data contoh (opsional)
```

Buka http://localhost. Admin panel di http://localhost/admin-panel/ (login sebagai akun staf).
Django admin di http://localhost/admin/.

Membuat `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Jika port 80 dipakai program lain, ubah `"80:80"` menjadi `"8080:80"` di `docker-compose.yml`
dan set `CSRF_TRUSTED_ORIGINS=http://localhost:8080` di `.env`.

## Menjalankan Tes

```bash
docker compose exec app python manage.py test --noinput
```

Tes mencakup perhitungan kuota, validasi input, status booking, hak akses halaman,
dan pembelian bersamaan (beberapa thread berebut tiket terakhir).

## Perintah Berguna

| Tujuan                       | Perintah                                                                 |
| ---------------------------- | ------------------------------------------------------------------------ |
| Batalkan booking kedaluwarsa | `docker compose exec app python manage.py expire_bookings`               |
| Migrasi setelah ubah model   | `docker compose exec app python manage.py makemigrations` lalu `migrate` |
| Log aplikasi                 | `docker compose logs -f app`                                             |
| Backup database              | `./scripts/backup.sh`                                                    |

## Struktur Proyek

```text
app/
  config/      pengaturan dan routing
  accounts/    register, login, logout
  events/      Category, Event, katalog, admin panel (event dan kategori)
  bookings/    Booking, services.py (logika kuota), admin panel (transaksi)
  templates/   Django Templates + Tailwind CSS (CDN)
nginx/         konfigurasi reverse proxy
scripts/       backup database
docs/          panduan deploy
```

## Batasan Versi Ini

- Satu event memiliki satu jadwal dan satu harga (bioskop: satu jam tayang = satu event).
- Pembayaran dikonfirmasi manual oleh admin (belum ada payment gateway).
- Belum ada pemilihan kursi, e-ticket QR, dan notifikasi email.
- Tailwind dimuat lewat CDN, cukup untuk demo, kurang ideal untuk produksi besar.

## Rencana Pengembangan

REST API (Django Ninja) untuk frontend Vue.js, payment gateway, e-ticket QR,
jadwal dan kursi bioskop, tipe tiket, email notifikasi.

Panduan deploy ke VPS: [docs/DEPLOY.md](docs/DEPLOY.md)
