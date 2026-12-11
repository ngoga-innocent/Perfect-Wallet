from decimal import Decimal

from django.db.models import Q, Sum
from rest_framework import serializers

from .models import Business


def _money(value):
    return f"{Decimal(value or 0):.2f}"


class BusinessSerializer(serializers.ModelSerializer):
    balance = serializers.SerializerMethodField()
    transaction_count = serializers.SerializerMethodField()

    class Meta:
        model = Business
        fields = [
            "id",
            "name",
            "description",
            "industry",
            "currency",
            "is_active",
            "balance",
            "transaction_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "balance",
            "transaction_count",
            "created_at",
            "updated_at",
        ]

    def get_balance(self, obj):
        # The list/detail queryset annotates ``balance_total``. Creating or
        # updating a business returns a fresh instance, so fall back to an
        # aggregate for those responses.
        total = getattr(obj, "balance_total", None)

        if total is None:
            totals = obj.transactions.aggregate(
                income=Sum(
                    "amount",
                    filter=Q(transaction_type="income"),
                ),
                expenses=Sum(
                    "amount",
                    filter=Q(transaction_type="expense"),
                ),
            )
            total = (totals["income"] or Decimal("0")) - (
                totals["expenses"] or Decimal("0")
            )

        return _money(total)

    def get_transaction_count(self, obj):
        count = getattr(obj, "transaction_count", None)

        if count is not None:
            return count

        return obj.transactions.count()

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Business name is required.")

        user = self.context["request"].user
        duplicates = Business.objects.filter(
            owner=user,
            name__iexact=name,
        )
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)

        if duplicates.exists():
            raise serializers.ValidationError(
                "You already have a business with this name."
            )

        return name

    def validate_currency(self, value):
        currency = value.strip().upper()
        if not currency:
            raise serializers.ValidationError("Currency is required.")
        return currency
