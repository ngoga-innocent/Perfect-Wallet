import django_filters

from .models import Category


class CategoryFilter(django_filters.FilterSet):
    transaction_type = django_filters.ChoiceFilter(
        field_name="transaction_type",
        choices=Category.TransactionType.choices,
    )
    is_active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = Category
        fields = ["transaction_type", "is_active"]
