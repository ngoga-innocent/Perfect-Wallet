from django.db.models import Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils.dateparse import parse_date

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated

from common.responses import ApiResponse
from transactions.models import Transaction
from transactions.serializers import TransactionSerializer

from .filters import BusinessFilter
from .models import Business
from .serializers import BusinessSerializer
from .services import BusinessService


MONEY_FIELD = DecimalField(max_digits=15, decimal_places=2)


class BusinessViewSet(viewsets.ModelViewSet):
    serializer_class = BusinessSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_class = BusinessFilter
    search_fields = ["name", "description", "industry"]
    ordering_fields = ["name", "created_at", "updated_at"]
    ordering = ["name"]

    def get_queryset(self):
        active = Q(transactions__deleted_at__isnull=True)

        income = Coalesce(
            Sum(
                "transactions__amount",
                filter=active & Q(
                    transactions__transaction_type=(
                        Transaction.TransactionType.INCOME
                    )
                ),
            ),
            Value(0, output_field=MONEY_FIELD),
        )
        expenses = Coalesce(
            Sum(
                "transactions__amount",
                filter=active & Q(
                    transactions__transaction_type=(
                        Transaction.TransactionType.EXPENSE
                    )
                ),
            ),
            Value(0, output_field=MONEY_FIELD),
        )

        return (
            Business.objects
            .filter(owner=self.request.user)
            .annotate(
                income_total=income,
                expense_total=expenses,
                transaction_count=Count(
                    "transactions",
                    filter=active,
                ),
            )
            .annotate(
                balance_total=F("income_total") - F("expense_total"),
            )
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def destroy(self, request, *args, **kwargs):
        """
        Businesses are never deleted.

        Deleting a business archives it by marking it inactive so that its
        transaction history and balances stay intact. Use a PATCH with
        ``is_active=True`` to reactivate it.
        """
        business = self.get_object()
        business.is_active = False
        business.save(update_fields=["is_active", "updated_at"])

        return ApiResponse.success(
            message="Business deactivated successfully.",
        )

    # ============================================================
    # Business transactions
    # ============================================================

    @action(
        detail=True,
        methods=["get"],
        url_path="transactions",
    )
    def transactions(self, request, pk=None):
        business = self.get_object()

        queryset = (
            Transaction.objects
            .filter(business=business)
            .select_related(
                "account",
                "destination_account",
                "category_ref",
                "business",
            )
        )

        transaction_type = request.query_params.get("transaction_type")
        if transaction_type:
            queryset = queryset.filter(
                transaction_type=transaction_type
            )

        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(description__icontains=search)
                | Q(category__icontains=search)
            )

        date_from = request.query_params.get("date_from")
        if date_from:
            parsed = parse_date(date_from)
            if parsed is None:
                raise ValidationError({
                    "date_from": "Use YYYY-MM-DD."
                })
            queryset = queryset.filter(
                transaction_date__date__gte=parsed
            )

        date_to = request.query_params.get("date_to")
        if date_to:
            parsed = parse_date(date_to)
            if parsed is None:
                raise ValidationError({
                    "date_to": "Use YYYY-MM-DD."
                })
            queryset = queryset.filter(
                transaction_date__date__lte=parsed
            )

        account_id = request.query_params.get("account")
        if account_id:
            queryset = queryset.filter(account_id=account_id)

        allowed_ordering = {
            "transaction_date",
            "-transaction_date",
            "created_at",
            "-created_at",
            "amount",
            "-amount",
        }
        ordering = request.query_params.get("ordering")
        if ordering in allowed_ordering:
            queryset = queryset.order_by(ordering, "-created_at")
        else:
            queryset = queryset.order_by(
                "-transaction_date",
                "-created_at",
            )

        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = TransactionSerializer(
                page,
                many=True,
                context=self.get_serializer_context(),
            )
            return self.get_paginated_response(serializer.data)

        serializer = TransactionSerializer(
            queryset,
            many=True,
            context=self.get_serializer_context(),
        )

        return ApiResponse.success(
            message="Business transactions retrieved successfully.",
            data=serializer.data,
        )

    # ============================================================
    # Performance
    # ============================================================

    @action(
        detail=True,
        methods=["get"],
        url_path="performance",
    )
    def performance(self, request, pk=None):
        business = self.get_object()

        try:
            data = BusinessService.performance(
                business=business,
                params=request.query_params,
            )
        except ValidationError as exc:
            return ApiResponse.error(
                message="Unable to calculate business performance.",
                errors=exc.detail,
                status=status.HTTP_400_BAD_REQUEST,
            )

        return ApiResponse.success(
            message="Business performance retrieved successfully.",
            data=data,
        )
