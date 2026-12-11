import re

from django.db import transaction as db_transaction
from rest_framework import serializers

from .models import Category


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "default_description",
            "transaction_type",
            "icon",
            "color",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Category name is required.")

        user = self.context["request"].user
        duplicates = Category.objects.filter(
            user=user,
            name__iexact=name,
        )
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)

        if duplicates.exists():
            raise serializers.ValidationError(
                "You already have a category with this name. "
                "If it is archived, reactivate it instead."
            )

        return name

    def validate_default_description(self, value):
        return value.strip()

    def validate_color(self, value):
        if value and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise serializers.ValidationError(
                "Use a six-digit hex color, for example #0B5D4A."
            )

        return value.upper()

    def update(self, instance, validated_data):
        previous_name = instance.name

        with db_transaction.atomic():
            category = super().update(instance, validated_data)

            # Keep the legacy free-text field in sync so older screens and
            # clients keep showing the current category name.
            if category.name != previous_name:
                category.transactions.update(category=category.name)

        return category
