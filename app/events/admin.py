from django.contrib import admin

from .models import Category, Event


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "event_date", "price", "quota", "capacity", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("title", "location")
    readonly_fields = ("quota", "created_at", "updated_at")