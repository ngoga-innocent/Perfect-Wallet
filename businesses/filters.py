import django_filters

from .models import Business


class BusinessFilter(django_filters.FilterSet):
    is_active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = Business
        fields = ["is_active"]
