import threading
import csv
import io


from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.http import Http404
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.conf import settings
from django.core import mail
from django.core.mail.backends.base import BaseEmailBackend

from events.tests import make_event
from events.models import Category, Event
from events.reports import event_sales

from . import services
from .models import Booking

User = get_user_model()
S = Booking.Status


def make_user(name="pembeli", **kwargs):
    return User.objects.create_user(name, email=f"{name}@example.com", password="x", **kwargs)


def expire(booking):
    Booking.objects.filter(pk=booking.pk).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )


class ServiceTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.event = make_event(capacity=10, price=100000)

    def quota(self):
        self.event.refresh_from_db()
        return self.event.quota

    # --- membuat booking ---
    def test_create_reduces_quota_and_computes_total(self):
        b = services.create_booking(self.user, self.event.pk, 3)
        self.assertEqual(self.quota(), 7)
        self.assertEqual(b.unit_price, 100000)
        self.assertEqual(b.total_price, 300000)
        self.assertEqual(b.status, S.PENDING)
        self.assertTrue(b.booking_code.startswith("TKT-"))
        self.assertGreater(b.expires_at, timezone.now())

    def test_invalid_quantity_is_rejected(self):
        for qty in (0, -1, -5, 6, 999):
            with self.subTest(qty=qty):
                with self.assertRaises(services.BookingError):
                    services.create_booking(self.user, self.event.pk, qty)
        self.assertEqual(self.quota(), 10)
        self.assertEqual(Booking.objects.count(), 0)

    def test_insufficient_quota_is_rejected(self):
        small = make_event(capacity=2, title="Kecil")
        with self.assertRaises(services.BookingError):
            services.create_booking(self.user, small.pk, 3)
        small.refresh_from_db()
        self.assertEqual(small.quota, 2)

    def test_last_ticket_can_be_bought_then_sold_out(self):
        one = make_event(capacity=1, title="Satu")
        services.create_booking(self.user, one.pk, 1)
        with self.assertRaises(services.BookingError):
            services.create_booking(make_user("lain"), one.pk, 1)
        one.refresh_from_db()
        self.assertEqual(one.quota, 0)

    def test_inactive_event_cannot_be_booked(self):
        self.event.is_active = False
        self.event.save()
        with self.assertRaises(Http404):
            services.create_booking(self.user, self.event.pk, 1)

    def test_past_event_cannot_be_booked(self):
        past = make_event(days=-1, title="Lewat")
        with self.assertRaises(services.BookingError):
            services.create_booking(self.user, past.pk, 1)

    # --- status ---
    def test_cancel_restores_quota_exactly_once(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        self.assertEqual(self.quota(), 8)
        services.change_status(b.pk, S.CANCELLED)
        self.assertEqual(self.quota(), 10)
        with self.assertRaises(services.BookingError):
            services.change_status(b.pk, S.CANCELLED)
        self.assertEqual(self.quota(), 10)

    def test_paid_keeps_quota_and_can_be_cancelled_later(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        services.change_status(b.pk, S.PAID)
        b.refresh_from_db()
        self.assertEqual(b.status, S.PAID)
        self.assertIsNotNone(b.paid_at)
        self.assertEqual(self.quota(), 8)
        services.change_status(b.pk, S.CANCELLED)
        self.assertEqual(self.quota(), 10)

    def test_cancelled_is_final(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        services.change_status(b.pk, S.CANCELLED)
        with self.assertRaises(services.BookingError):
            services.change_status(b.pk, S.PAID)

    def test_expired_booking_cannot_be_paid(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        expire(b)
        with self.assertRaises(services.BookingError):
            services.change_status(b.pk, S.PAID)

    def test_unknown_booking_id(self):
        with self.assertRaises(services.BookingError):
            services.change_status(999999, S.PAID)

    # --- pembatalan oleh pemilik ---
    def test_owner_can_cancel_pending(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        services.cancel_own_booking(b.pk, self.user)
        self.assertEqual(self.quota(), 10)

    def test_other_user_cannot_cancel(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        with self.assertRaises(services.BookingError):
            services.cancel_own_booking(b.pk, make_user("orang-lain"))
        b.refresh_from_db()
        self.assertEqual(b.status, S.PENDING)

    def test_owner_cannot_cancel_paid(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        services.change_status(b.pk, S.PAID)
        with self.assertRaises(services.BookingError):
            services.cancel_own_booking(b.pk, self.user)

    # --- kedaluwarsa ---
    def test_expire_booking_service(self):
        fresh = services.create_booking(self.user, self.event.pk, 1)
        old = services.create_booking(self.user, self.event.pk, 2)
        paid = services.create_booking(self.user, self.event.pk, 1)
        services.change_status(paid.pk, S.PAID)
        expire(old)
        expire(paid)  # sudah lunas: tidak boleh ikut dibatalkan

        self.assertFalse(services.expire_booking(fresh.pk))
        self.assertTrue(services.expire_booking(old.pk))
        self.assertFalse(services.expire_booking(old.pk))
        self.assertFalse(services.expire_booking(paid.pk))
        self.assertEqual(self.quota(), 10 - 1 - 1)  # fresh (1) dan paid (1) tetap menahan kuota

    def test_expire_command(self):
        old = services.create_booking(self.user, self.event.pk, 3)
        keep = services.create_booking(self.user, self.event.pk, 1)
        expire(old)
        call_command("expire_bookings")
        old.refresh_from_db()
        keep.refresh_from_db()
        self.assertEqual(old.status, S.CANCELLED)
        self.assertEqual(keep.status, S.PENDING)
        self.assertEqual(self.quota(), 9)


class ViewTests(TestCase):
    def setUp(self):
        self.user = make_user("budi")
        self.other = make_user("sari")
        self.staff = make_user("admin1", is_staff=True)
        self.event = make_event(capacity=10, price=100000)

    def quota(self):
        self.event.refresh_from_db()
        return self.event.quota

    def test_checkout_requires_login(self):
        url = reverse("bookings:checkout", args=[self.event.pk])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/accounts/login/", resp["Location"])

    def test_checkout_post_creates_booking(self):
        self.client.force_login(self.user)
        url = reverse("bookings:checkout", args=[self.event.pk])
        resp = self.client.post(url, {"quantity": "2"})
        self.assertRedirects(resp, reverse("bookings:my_tickets"))
        self.assertEqual(Booking.objects.filter(user=self.user).count(), 1)
        self.assertEqual(self.quota(), 8)

    def test_checkout_rejects_bad_input(self):
        self.client.force_login(self.user)
        url = reverse("bookings:checkout", args=[self.event.pk])
        for value in ("abc", "", "-5", "0", "999"):
            with self.subTest(value=value):
                self.client.post(url, {"quantity": value})
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(self.quota(), 10)

    def test_my_tickets_shows_only_own_bookings(self):
        mine = services.create_booking(self.user, self.event.pk, 1)
        theirs = services.create_booking(self.other, self.event.pk, 1)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("bookings:my_tickets"))
        self.assertContains(resp, mine.booking_code)
        self.assertNotContains(resp, theirs.booking_code)

    def test_cancel_requires_post(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("bookings:cancel", args=[b.pk]))
        self.assertEqual(resp.status_code, 405)

    def test_cannot_cancel_someone_elses_booking(self):
        b = services.create_booking(self.other, self.event.pk, 1)
        self.client.force_login(self.user)
        self.client.post(reverse("bookings:cancel", args=[b.pk]))
        b.refresh_from_db()
        self.assertEqual(b.status, S.PENDING)
        self.assertEqual(self.quota(), 9)

    def test_ticket_detail_requires_login(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        resp = self.client.get(reverse("bookings:ticket_detail", args=[b.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/accounts/login/", resp["Location"])

    def test_ticket_detail_owner_sees_booking_code(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("bookings:ticket_detail", args=[b.pk]))
        self.assertContains(resp, b.booking_code)

    def test_ticket_detail_of_other_user_is_404(self):
        b = services.create_booking(self.other, self.event.pk, 1)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("bookings:ticket_detail", args=[b.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_ticket_is_valid_only_when_paid(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.user)
        url = reverse("bookings:ticket_detail", args=[b.pk])

        resp = self.client.get(url)
        self.assertContains(resp, "Tiket belum berlaku")
        self.assertNotContains(resp, "TIKET VALID")

        services.change_status(b.pk, S.PAID)
        self.assertContains(self.client.get(url), "TIKET VALID")

        services.change_status(b.pk, S.CANCELLED)
        resp = self.client.get(url)
        self.assertContains(resp, "tiket tidak berlaku")
        self.assertNotContains(resp, "TIKET VALID")

    # --- admin panel ---
    PANEL_URLS = [
        "panel:dashboard",
        "panel:event_list",
        "panel:category_list",
        "panel:booking_list",
    ]

    def test_panel_redirects_anonymous_to_login(self):
        for name in self.PANEL_URLS:
            with self.subTest(name=name):
                resp = self.client.get(reverse(name))
                self.assertEqual(resp.status_code, 302)
                self.assertIn("/accounts/login/", resp["Location"])

    def test_panel_forbidden_for_normal_user(self):
        self.client.force_login(self.user)
        for name in self.PANEL_URLS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_panel_open_for_staff(self):
        self.client.force_login(self.staff)
        for name in self.PANEL_URLS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_normal_user_cannot_change_status(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.user)
        resp = self.client.post(reverse("panel:booking_status", args=[b.pk]), {"status": "paid"})
        self.assertEqual(resp.status_code, 403)
        b.refresh_from_db()
        self.assertEqual(b.status, S.PENDING)

    def test_staff_can_mark_paid_and_cancel(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        self.client.force_login(self.staff)
        url = reverse("panel:booking_status", args=[b.pk])

        self.client.post(url, {"status": "paid"})
        b.refresh_from_db()
        self.assertEqual(b.status, S.PAID)
        self.assertEqual(self.quota(), 8)

        self.client.post(url, {"status": "cancelled"})
        b.refresh_from_db()
        self.assertEqual(b.status, S.CANCELLED)
        self.assertEqual(self.quota(), 10)

    def test_status_endpoint_ignores_invalid_status(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.staff)
        self.client.post(reverse("panel:booking_status", args=[b.pk]), {"status": "pending"})
        b.refresh_from_db()
        self.assertEqual(b.status, S.PENDING)

    def test_dashboard_counts_only_paid(self):
        paid = services.create_booking(self.user, self.event.pk, 2)
        services.create_booking(self.other, self.event.pk, 1)  # pending
        services.change_status(paid.pk, S.PAID)

        self.client.force_login(self.staff)
        resp = self.client.get(reverse("panel:dashboard"))
        self.assertEqual(resp.context["tickets_sold"], 2)
        self.assertEqual(resp.context["revenue"], 200000)
        self.assertEqual(resp.context["pending_count"], 1)

    def test_verify_requires_staff(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        url = reverse("panel:verify_code", args=[b.booking_code])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_verify_shows_status(self):
        b = services.create_booking(self.user, self.event.pk, 2)
        self.client.force_login(self.staff)
        url = reverse("panel:verify_code", args=[b.booking_code])

        self.assertContains(self.client.get(url), "BELUM DIBAYAR")

        services.change_status(b.pk, S.PAID)
        self.assertContains(self.client.get(url), "TIKET VALID")

        services.change_status(b.pk, S.CANCELLED)
        resp = self.client.get(url)
        self.assertContains(resp, "DIBATALKAN")
        self.assertNotContains(resp, "TIKET VALID")

    def test_verify_unknown_code(self):
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("panel:verify_code", args=["TKT-TIDAKADA"]))
        self.assertContains(resp, "tidak ditemukan")

    def test_verify_search_normalizes_code(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("panel:verify"), {"code": b.booking_code.lower()})
        self.assertContains(resp, b.booking_code)
    
    def test_qr_only_for_paid_owner(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        url = reverse("bookings:ticket_qr", args=[b.pk])

        self.assertEqual(self.client.get(url).status_code, 302)  # belum login

        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 404)  # masih pending

        services.change_status(b.pk, S.PAID)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", resp.content)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)  # bukan pemilik

    def test_ticket_page_shows_qr_only_when_paid(self):
        b = services.create_booking(self.user, self.event.pk, 1)
        self.client.force_login(self.user)
        url = reverse("bookings:ticket_detail", args=[b.pk])
        self.assertNotContains(self.client.get(url), "qr.svg")
        services.change_status(b.pk, S.PAID)
        self.assertContains(self.client.get(url), "qr.svg")


class ConcurrencyTests(TransactionTestCase):
    """Beberapa thread, masing-masing dengan koneksi database sendiri."""

    def run_threads(self, target, args_list):
        barrier = threading.Barrier(len(args_list))
        results = []

        def worker(*args):
            try:
                barrier.wait(timeout=10)  # semua thread mulai bersamaan
                target(*args)
                results.append("ok")
            except services.BookingError:
                results.append("ditolak")
            except Exception as exc:  # error tak terduga harus terlihat di hasil tes
                results.append(f"error: {exc!r}")
            finally:
                connection.close()

        threads = [threading.Thread(target=worker, args=a) for a in args_list]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        return results

    def test_many_buyers_never_oversell(self):
        event = make_event(capacity=3)
        users = [make_user(f"p{i}") for i in range(8)]

        results = self.run_threads(
            lambda user: services.create_booking(user, event.pk, 1),
            [(u,) for u in users],
        )

        self.assertEqual(results.count("ok"), 3, results)
        self.assertEqual(results.count("ditolak"), 5, results)
        event.refresh_from_db()
        self.assertEqual(event.quota, 0)
        self.assertEqual(Booking.objects.count(), 3)

    def test_double_cancel_restores_quota_once(self):
        event = make_event(capacity=10)
        booking = services.create_booking(make_user(), event.pk, 4)

        results = self.run_threads(
            lambda: services.change_status(booking.pk, S.CANCELLED),
            [() for _ in range(4)],
        )

        self.assertEqual(results.count("ok"), 1, results)
        self.assertEqual(results.count("ditolak"), 3, results)
        event.refresh_from_db()
        self.assertEqual(event.quota, 10)

class ReportTests(TestCase):
    def setUp(self):
        self.staff = make_user("admin2", is_staff=True)
        self.user = make_user("pembeli2")
        self.event = make_event(capacity=20, price=100000, title="Konser Laporan")

        paid = services.create_booking(self.user, self.event.pk, 2)
        services.change_status(paid.pk, S.PAID)
        services.create_booking(self.user, self.event.pk, 1)  # menunggu
        gone = services.create_booking(self.user, self.event.pk, 3)
        services.change_status(gone.pk, S.CANCELLED)

    def row_for(self, title):
        return next(r for r in event_sales() if r.title == title)

    def parse_csv(self, resp):
        text = resp.content.decode("utf-8-sig")
        data = list(csv.reader(io.StringIO(text), delimiter=";"))
        col = {name: i for i, name in enumerate(data[0])}
        return col, data[1:]

    def make_festival(self):
        return Event.objects.create(
            category=Category.objects.create(name="Festival"),
            title="Festival Uji",
            location="Malang",
            event_date=timezone.now() + timedelta(days=3),
            price=0,
            capacity=5,
        )

    def test_report_requires_staff(self):
        for name in ("panel:report", "panel:report_csv"):
            with self.subTest(name=name):
                url = reverse(name)
                self.assertEqual(self.client.get(url).status_code, 302)
                self.client.force_login(self.user)
                self.assertEqual(self.client.get(url).status_code, 403)
                self.client.force_login(self.staff)
                self.assertEqual(self.client.get(url).status_code, 200)
                self.client.logout()

    def test_numbers_per_event(self):
        r = self.row_for("Konser Laporan")
        self.assertEqual(r.paid_tickets, 2)
        self.assertEqual(r.paid_revenue, 200000)
        self.assertEqual(r.pending_tickets, 1)
        self.assertEqual(r.cancelled_tickets, 3)
        self.assertEqual(r.held, 3)

    def test_event_without_bookings_is_zero(self):
        make_event(title="Sepi")
        r = self.row_for("Sepi")
        self.assertEqual(
            (r.paid_tickets, r.paid_revenue, r.pending_tickets, r.cancelled_tickets),
            (0, 0, 0, 0),
        )

    def test_filters(self):
        other = self.make_festival()
        old = make_event(title="Sudah Lewat", days=-2)

        self.assertEqual({e.pk for e in event_sales(category="festival")}, {other.pk})
        self.assertEqual({e.pk for e in event_sales(q="Laporan")}, {self.event.pk})
        self.assertIn(old.pk, {e.pk for e in event_sales(scope="past")})
        self.assertNotIn(old.pk, {e.pk for e in event_sales(scope="upcoming")})
        self.assertIn(self.event.pk, {e.pk for e in event_sales(scope="upcoming")})

    def test_report_page_totals(self):
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("panel:report"))
        self.assertEqual(resp.context["totals"]["paid_tickets"], 2)
        self.assertEqual(resp.context["totals"]["paid_revenue"], 200000)
        self.assertEqual(resp.context["totals"]["pending_tickets"], 1)
        self.assertContains(resp, "Konser Laporan")

    def test_csv_download(self):
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("panel:report_csv"))
        self.assertTrue(resp["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment", resp["Content-Disposition"])
        self.assertTrue(resp.content.startswith(b"\xef\xbb\xbf"))

        col, rows = self.parse_csv(resp)
        row = next(r for r in rows if r[col["Judul"]] == "Konser Laporan")
        self.assertEqual(row[col["Tiket terjual (lunas)"]], "2")
        self.assertEqual(row[col["Pendapatan (lunas)"]], "200000")
        self.assertEqual(row[col["Tiket menunggu"]], "1")
        self.assertEqual(row[col["Keterisian (%)"]], "15")

    def test_csv_respects_filters(self):
        self.make_festival()
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("panel:report_csv"), {"category": "festival"})
        col, rows = self.parse_csv(resp)
        self.assertEqual([r[col["Judul"]] for r in rows], ["Festival Uji"])

    def test_csv_neutralizes_formulas(self):
        make_event(title="=1+1")
        self.client.force_login(self.staff)
        col, rows = self.parse_csv(self.client.get(reverse("panel:report_csv")))
        titles = [r[col["Judul"]] for r in rows]
        self.assertIn("'=1+1", titles)
        self.assertNotIn("=1+1", titles)

class BrokenEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise ConnectionError("SMTP mati")


class NotificationTests(TestCase):
    def setUp(self):
        self.user = make_user("penerima")
        self.event = make_event(capacity=10, price=100000, title="Konser Email")

    def place(self, qty=2):
        with self.captureOnCommitCallbacks(execute=True):
            return services.create_booking(self.user, self.event.pk, qty)

    def test_created_email(self):
        b = self.place(2)
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, [self.user.email])
        self.assertIn(b.booking_code, msg.subject)
        self.assertIn("Konser Email", msg.body)
        self.assertIn("Rp200.000", msg.body)
        self.assertIn(
            settings.SITE_URL + reverse("bookings:ticket_detail", args=[b.pk]), msg.body
        )

    def test_paid_email(self):
        b = self.place()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            services.change_status(b.pk, S.PAID)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("dikonfirmasi", mail.outbox[0].subject)

    def test_cancel_email_and_refund_note(self):
        b = self.place()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            services.cancel_own_booking(b.pk, self.user)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("dibatalkan", mail.outbox[0].subject)
        self.assertNotIn("pengembalian dana", mail.outbox[0].body)

        paid = self.place()
        with self.captureOnCommitCallbacks(execute=True):
            services.change_status(paid.pk, S.PAID)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            services.change_status(paid.pk, S.CANCELLED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("pengembalian dana", mail.outbox[0].body)

    def test_no_email_without_address(self):
        nomail = User.objects.create_user("tanpaemail", password="x")
        with self.captureOnCommitCallbacks(execute=True):
            services.create_booking(nomail, self.event.pk, 1)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_BACKEND="bookings.tests.BrokenEmailBackend")
    def test_email_failure_does_not_break_booking(self):
        with self.assertLogs("bookings.notifications", level="ERROR"):
            with self.captureOnCommitCallbacks(execute=True):
                b = services.create_booking(self.user, self.event.pk, 1)
        b.refresh_from_db()
        self.assertEqual(b.status, S.PENDING)
        self.event.refresh_from_db()
        self.assertEqual(self.event.quota, 9)

    def test_email_is_deferred_until_commit(self):
        with self.captureOnCommitCallbacks() as callbacks:
            services.create_booking(self.user, self.event.pk, 1)
            self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(len(mail.outbox), 0)
        callbacks[0]()
        self.assertEqual(len(mail.outbox), 1)

    def test_expiry_sends_cancel_email(self):
        b = self.place(1)
        mail.outbox.clear()
        expire(b)
        with self.captureOnCommitCallbacks(execute=True):
            call_command("expire_bookings", stdout=io.StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("dibatalkan", mail.outbox[0].subject)