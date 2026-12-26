from ninja import NinjaAPI

from .events import categories_router, events_router

api = NinjaAPI(
    title="TiketKu API",
    version="1.0.0",
    description="API untuk katalog event dan pemesanan tiket.",
)
api.add_router("/categories", categories_router)
api.add_router("/events", events_router)