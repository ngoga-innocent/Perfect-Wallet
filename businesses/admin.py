from django.contrib import admin

from .models import Business


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "owner",
        "currency",
        "is_active",
        "updated_at",
    )
    list_filter = ("is_active", "currency")
    search_fields = ("name", "description", "industry", "owner__email")
    readonly_fields = ("created_at", "updated_at")
