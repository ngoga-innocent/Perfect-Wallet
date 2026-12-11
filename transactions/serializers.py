from decimal import Decimal

from django.db.models import Q
from rest_framework import serializers

from Accounts.models import Account
from businesses.models import Business
from categories.models import Category
from .models import Transaction

class InsufficientBalanceError(Exception):
    pass
class TransactionSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(
        source="account.name",
        read_only=True,
    )

    destination_account_name = serializers.CharField(
        source="destination_account.name",
        read_only=True,
    )

    category_id = serializers.PrimaryKeyRelatedField(
        source="category_ref",
        queryset=Category.objects.all(),
        required=False,
        allow_null=True,
    )

    business = serializers.PrimaryKeyRelatedField(
        queryset=Business.objects.all(),
        required=False,
        allow_null=True,
    )

    business_name = serializers.CharField(
        source="business.name",
        read_only=True,
    )

    class Meta:
        model = Transaction
        fields = [
            "id",
            "account",
            "account_name",
            "destination_account",
            "destination_account_name",
            "transaction_type",
            "amount",
            "category",
            "category_id",
            "business",
            "business_name",
            "description",
            "transaction_date",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "account_name",
            "destination_account_name",
            "business_name",
            "created_at",
            "updated_at",
        ]

    def validate_account(self, account):
        user = self.context["request"].user

        if account.owner_id != user.id:
            raise serializers.ValidationError(
                "You do not have access to this account."
            )

        return account

    def validate_destination_account(self, account):
        if account is None:
            return account

        user = self.context["request"].user

        if account.owner_id != user.id:
            raise serializers.ValidationError(
                "You do not have access to this account."
            )

        return account

    def validate_category_id(self, category):
        if category is None:
            return category

        user = self.context["request"].user
        if category.user_id != user.id:
            raise serializers.ValidationError(
                "You do not have access to this category."
            )
        if not category.is_active:
            raise serializers.ValidationError(
                "This category is inactive. Reactivate it before using it."
            )

        return category

    def validate_business(self, business):
        if business is None:
            return business

        user = self.context["request"].user

        if business.owner_id != user.id:
            raise serializers.ValidationError(
                "You do not have access to this business."
            )

        if not business.is_active:
            raise serializers.ValidationError(
                "This business is inactive. Reactivate it before using it."
            )

        return business

    def validate(self, attrs):
        transaction_type = attrs.get(
            "transaction_type",
            getattr(self.instance, "transaction_type", None),
        )

        account = attrs.get(
            "account",
            getattr(self.instance, "account", None),
        )

        destination_account = attrs.get(
            "destination_account",
            getattr(self.instance, "destination_account", None),
        )

        amount = attrs.get(
            "amount",
            getattr(self.instance, "amount", None),
        )

        business = attrs.get(
            "business",
            getattr(self.instance, "business", None),
        )

        # -----------------------------------------
        # General amount validation
        # -----------------------------------------
        if amount is not None and amount <= Decimal("0"):
            raise serializers.ValidationError({
                "amount": "Amount must be greater than zero."
            })

        # -----------------------------------------
        # Business entries
        # -----------------------------------------
        # A business behaves like its own wallet: it only has income and
        # expense entries, and each entry moves money through a real
        # account. Business entries cannot be transfers or loans.
        business_types = [
            Transaction.TransactionType.INCOME,
            Transaction.TransactionType.EXPENSE,
        ]

        if business is not None:
            if transaction_type not in business_types:
                raise serializers.ValidationError({
                    "business": (
                        "Business entries must be income or expense "
                        "transactions."
                    )
                })

            if account and (
                account.currency.upper() != business.currency.upper()
            ):
                raise serializers.ValidationError({
                    "business": (
                        f"Account '{account.name}' uses {account.currency}, "
                        f"but business '{business.name}' uses "
                        f"{business.currency}. They must match."
                    )
                })

        # -----------------------------------------
        # Income / Expense
        # -----------------------------------------
        if transaction_type in business_types:
            if destination_account is not None:
                raise serializers.ValidationError({
                    "destination_account": (
                        "Destination account is only allowed for transfers."
                    )
                })

        # -----------------------------------------
        # Transfer
        # -----------------------------------------
        if transaction_type == Transaction.TransactionType.TRANSFER:
            if destination_account is None:
                raise serializers.ValidationError({
                    "destination_account": (
                        "Destination account is required for transfers."
                    )
                })

            if account and destination_account:
                if account.pk == destination_account.pk:
                    raise serializers.ValidationError({
                        "destination_account": (
                            "Source and destination accounts "
                            "must be different."
                        )
                    })

        # -----------------------------------------
        # Loan
        # -----------------------------------------
        if transaction_type == Transaction.TransactionType.LOAN:
            if destination_account is not None:
                raise serializers.ValidationError({
                    "destination_account": (
                        "Destination account is only allowed for transfers."
                    )
                })

        # -----------------------------------------
        # Category relationship and defaults
        # -----------------------------------------
        if "category_ref" in attrs:
            category = attrs["category_ref"]
        elif "category" in attrs:
            # A legacy category name replaces any previous relationship.
            category = None
        else:
            category = getattr(self.instance, "category_ref", None)

        if category:
            if transaction_type not in [
                Transaction.TransactionType.INCOME,
                Transaction.TransactionType.EXPENSE,
            ]:
                raise serializers.ValidationError({
                    "category_id": (
                        "Custom categories are only available for income "
                        "and expense transactions."
                    )
                })

            if (
                category.transaction_type != Category.TransactionType.BOTH
                and category.transaction_type != transaction_type
            ):
                raise serializers.ValidationError({
                    "category_id": (
                        f"The '{category.name}' category can only be used "
                        f"for {category.transaction_type} transactions."
                    )
                })

        if "category_ref" in attrs:
            if category:
                attrs["category"] = category.name

                # Only fill the description from the category when it is
                # still empty, so user-written descriptions are preserved.
                if self.instance is None and not attrs.get("description"):
                    attrs["description"] = category.default_description
                elif "description" in attrs and not attrs["description"]:
                    attrs["description"] = category.default_description
            elif not attrs.get("category"):
                # Explicitly removing a category also clears the legacy name.
                attrs["category"] = ""
        elif "category" in attrs:
            attrs["category_ref"] = None
            attrs["category"] = attrs["category"].strip()

        return attrs

    def create(self, validated_data):
        user = self.context["request"].user

        return Transaction.objects.create(
            user=user,
            **validated_data,
        )