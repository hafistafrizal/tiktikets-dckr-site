from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from events.models import Category, Event
from events.tests import make_event


class ApiTests(TestCase):
    def get(self, path, **params):
        return self.client.get(path, params)

    def titles(self, resp):
        return [e["title"] for e in resp.json()["items"]]

    # --- dokumentasi ---
    def test_docs_and_schema_are_available(self):
        self.assertEqual(self.client.get("/api/docs").status_code, 200)
        schema = self.client.get("/api/openapi.json").json()
        for path in ("/api/categories", "/api/events", "/api/events/{event_id}"):
            self.assertIn(path, schema["paths"])

    # --- kategori ---
    def test_categories(self):
        Category.objects.create(name="Festival")
        Category.objects.create(name="Bioskop")
        data = self.get("/api/categories").json()
        self.assertEqual([c["name"] for c in data], ["Bioskop", "Festival"])
        self.assertEqual(data[0]["slug"], "bioskop")

    # --- daftar event ---
    def test_list_hides_inactive_and_past_events(self):
        make_event(title="Tampil")
        make_event(title="Nonaktif", is_active=False)
        make_event(title="Lewat", days=-1)
        resp = self.get("/api/events")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.titles(resp), ["Tampil"])
        self.assertEqual(resp.json()["count"], 1)

    def test_list_is_ordered_by_nearest_date(self):
        make_event(title="Jauh", days=30)
        make_event(title="Dekat", days=2)
        self.assertEqual(self.titles(self.get("/api/events")), ["Dekat", "Jauh"])

    def test_list_filters(self):
        make_event(title="Konser Surabaya")
        festival = Category.objects.create(name="Festival")
        make_event(title="Festival Malang", days=3)
        Event.objects.filter(title="Festival Malang").update(category=festival, location="Malang")

        self.assertEqual(self.titles(self.get("/api/events", category="festival")), ["Festival Malang"])
        self.assertEqual(self.titles(self.get("/api/events", q="malang")), ["Festival Malang"])
        self.assertEqual(self.titles(self.get("/api/events", q="Surabaya")), ["Konser Surabaya"])
        self.assertEqual(self.titles(self.get("/api/events", q="tidak-ada")), [])

    def test_list_pagination(self):
        for i in range(5):
            make_event(title=f"E{i}", days=i + 1)
        resp = self.get("/api/events", page_size=2, page=3)
        data = resp.json()
        self.assertEqual(data["count"], 5)
        self.assertEqual([e["title"] for e in data["items"]], ["E4"])

    def test_invalid_page_is_rejected(self):
        self.assertEqual(self.get("/api/events", page=0).status_code, 422)

    def test_list_query_count_does_not_grow_with_events(self):
        make_event(title="A")
        with CaptureQueriesContext(connection) as one:
            self.get("/api/events")
        for i in range(5):
            make_event(title=f"B{i}")
        with CaptureQueriesContext(connection) as many:
            self.get("/api/events")
        self.assertEqual(len(one), len(many))

    # --- detail ---
    def test_detail_fields(self):
        event = make_event(title="Konser Detail", price=150000, capacity=10, description="Deskripsi")
        resp = self.get(f"/api/events/{event.pk}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["title"], "Konser Detail")
        self.assertEqual(data["price"], 150000)  # angka, bukan teks
        self.assertIsInstance(data["price"], int)
        self.assertEqual((data["capacity"], data["quota"]), (10, 10))
        self.assertEqual(data["category"]["name"], "Konser")
        self.assertEqual(data["description"], "Deskripsi")
        self.assertFalse(data["is_sold_out"])
        self.assertFalse(data["is_past"])

    def test_detail_sold_out_flag(self):
        event = make_event(capacity=3)
        Event.objects.filter(pk=event.pk).update(quota=0)
        self.assertTrue(self.get(f"/api/events/{event.pk}").json()["is_sold_out"])

    def test_detail_poster_urls(self):
        uploaded = make_event(title="Upload", poster="posters/a.jpg")
        external = make_event(title="Luar", poster_url="https://example.com/p.jpg")
        none = make_event(title="Kosong")
        self.assertEqual(
            self.get(f"/api/events/{uploaded.pk}").json()["poster"],
            "http://testserver/media/posters/a.jpg",
        )
        self.assertEqual(self.get(f"/api/events/{external.pk}").json()["poster"], "https://example.com/p.jpg")
        self.assertEqual(self.get(f"/api/events/{none.pk}").json()["poster"], "")

    def test_detail_404(self):
        inactive = make_event(is_active=False)
        for pk in (inactive.pk, 999999):
            with self.subTest(pk=pk):
                resp = self.get(f"/api/events/{pk}")
                self.assertEqual(resp.status_code, 404)
                self.assertEqual(resp.json(), {"detail": "Not Found"})

    def test_past_event_detail_is_visible_but_flagged(self):
        past = make_event(title="Lama", days=-2)
        resp = self.get(f"/api/events/{past.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["is_past"])

    # --- hanya baca ---
    def test_api_is_read_only(self):
        event = make_event()
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                resp = getattr(self.client, method)("/api/events")
                self.assertIn(resp.status_code, (404, 405))
                resp = getattr(self.client, method)(f"/api/events/{event.pk}")
                self.assertIn(resp.status_code, (404, 405))