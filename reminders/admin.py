from django.contrib import admin

from .models import (
    FinancialReminder,
    ReminderNotification,
    UserDevice,
)


@admin.register(FinancialReminder)
class FinancialReminderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "user",
        "amount",
        "payment_date",
        "recurrence",
        "status",
        "days_until_due_column",
        "is_overdue_column",
        "generated_from",
    )

    list_filter = (
        "status",
        "recurrence",
    )

    search_fields = (
        "name",
        "user__email",
    )

    readonly_fields = (
        "days_until_due_column",
        "days_overdue_column",
        "is_overdue_column",
        "created_at",
        "updated_at",
    )

    @admin.display(description="Days until due")
    def days_until_due_column(self, obj):
        return obj.days_until_due

    @admin.display(description="Days overdue")
    def days_overdue_column(self, obj):
        return obj.days_overdue

    @admin.display(description="Overdue", boolean=True)
    def is_overdue_column(self, obj):
        return obj.is_overdue


@admin.register(ReminderNotification)
class ReminderNotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "reminder",
        "user",
        "notification_date",
        "channel",
        "sent_at",
    )

    list_filter = (
        "channel",
        "notification_date",
    )

    search_fields = (
        "reminder__name",
        "user__email",
    )


@admin.register(UserDevice)
class UserDeviceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "platform",
        "device_name",
        "is_active",
        "last_registered_at",
    )

    list_filter = (
        "platform",
        "is_active",
    )

    search_fields = (
        "user__email",
        "expo_push_token",
    )
