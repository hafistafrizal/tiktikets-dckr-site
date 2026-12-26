from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("checkout/<int:event_id>/", views.checkout, name="checkout"),
    path("my-tickets/", views.my_tickets, name="my_tickets"),
    path("<int:pk>/cancel/", views.cancel, name="cancel"),
    path("<int:pk>/", views.ticket_detail, name="ticket_detail"),
    path("<int:pk>/qr.svg", views.ticket_qr, name="ticket_qr"),
]