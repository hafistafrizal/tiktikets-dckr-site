from django.urls import path

from bookings import admin_views as bookings_views
from events import admin_views as events_views
from events import report_views

app_name = "panel"

urlpatterns = [
    path("", events_views.dashboard, name="dashboard"),
    path("events/", events_views.event_list, name="event_list"),
    path("events/create/", events_views.event_create, name="event_create"),
    path("events/<int:pk>/edit/", events_views.event_edit, name="event_edit"),
    path("events/<int:pk>/delete/", events_views.event_delete, name="event_delete"),
    path("categories/", events_views.category_list, name="category_list"),
    path("categories/create/", events_views.category_create, name="category_create"),
    path("categories/<int:pk>/edit/", events_views.category_edit, name="category_edit"),
    path("categories/<int:pk>/delete/", events_views.category_delete, name="category_delete"),
    path("bookings/", bookings_views.booking_list, name="booking_list"),
    path("bookings/<int:pk>/status/", bookings_views.booking_status, name="booking_status"),
    path("verify/", bookings_views.verify_ticket, name="verify"),
    path("verify/<str:code>/", bookings_views.verify_ticket, name="verify_code"),
    path("reports/", report_views.sales_report, name="report"),
    path("reports/export.csv", report_views.sales_report_csv, name="report_csv"),
]