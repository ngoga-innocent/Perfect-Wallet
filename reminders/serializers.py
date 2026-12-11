from decimal import Decimal

from rest_framework import serializers

from .models import FinancialReminder


class FinancialReminderSerializer(
    serializers.ModelSerializer
):
    reminder_date = serializers.ReadOnlyField()

    is_overdue = serializers.BooleanField(read_only=True)

    days_overdue = serializers.IntegerField(read_only=True)

    days_until_due = serializers.IntegerField(read_only=True)

    class Meta:
        model = FinancialReminder

        fields = [
            "id",
            "name",
            "amount",
            "payment_date",
            "remind_days_before",
            "reminder_date",
            "recurrence",
            "status",
            "is_overdue",
            "days_overdue",
            "days_until_due",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "reminder_date",
            "status",
            "is_overdue",
            "days_overdue",
            "days_until_due",
            "created_at",
            "updated_at",
        ]

    def validate_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Reminder name is required."
            )

        return value

    def validate_amount(self, value):
        if value <= Decimal("0"):
            raise serializers.ValidationError(
                "Amount must be greater than zero."
            )

        return value

    def validate_remind_days_before(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Reminder days cannot be negative."
            )

        return value

    def validate(self, attrs):
        payment_date = attrs.get(
            "payment_date",
            getattr(
                self.instance,
                "payment_date",
                None,
            ),
        )

        # Reminders may be created with a past payment date so that debts
        # that are already overdue can be registered. The overdue cadence
        # (see reminders.services.cadence) decides when to notify.
        if payment_date is None:
            raise serializers.ValidationError({
                "payment_date": "A payment date is required.",
            })

        return attrs
from rest_framework import serializers

from .models import UserDevice


class UserDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserDevice
        fields = [
            "id",
            "expo_push_token",
            "platform",
            "device_name",
            "is_active",
            "created_at",
            "updated_at",
            "last_registered_at",
        ]
        read_only_fields = [
            "id",
            "is_active",
            "created_at",
            "updated_at",
            "last_registered_at",
        ]