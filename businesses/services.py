from collections import OrderedDict
from decimal import Decimal

from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError

from transactions.models import Transaction


class BusinessService:
    """
    Reporting helpers for business wallets.

    A business only records income and expense transactions. Its balance and
    performance are derived from those transactions, so the business ledger
    and the selected account ledger always agree.
    """

    @staticmethod
    def _money(value):
        return f"{Decimal(value or 0):.2f}"

    @staticmethod
    def _parse_date(value, field):
        if not value:
            return None

        parsed = parse_date(str(value))
        if parsed is None:
            raise ValidationError({
                field: "Use a valid date in YYYY-MM-DD format."
            })

        return parsed

    @staticmethod
    def performance(*, business, params):
        date_from = BusinessService._parse_date(
            params.get("date_from"),
            "date_from",
        )
        date_to = BusinessService._parse_date(
            params.get("date_to"),
            "date_to",
        )

        if date_from and date_to and date_from > date_to:
            raise ValidationError({
                "date_to": "date_to must be on or after date_from."
            })

        queryset = (
            Transaction.objects
            .filter(business=business)
            .select_related("account", "category_ref")
        )

        if date_from:
            queryset = queryset.filter(
                transaction_date__date__gte=date_from
            )

        if date_to:
            queryset = queryset.filter(
                transaction_date__date__lte=date_to
            )

        account_id = params.get("account")

        if account_id not in (None, ""):
            try:
                account_id = int(account_id)
            except (TypeError, ValueError):
                raise ValidationError({
                    "account": "Account must be a whole number."
                })

            queryset = queryset.filter(account_id=account_id)

        income = Decimal("0")
        expenses = Decimal("0")
        transaction_count = 0
        by_category = OrderedDict()
        monthly = OrderedDict()

        for tx in queryset.order_by("transaction_date", "id"):
            amount = tx.amount or Decimal("0")

            if tx.transaction_type == Transaction.TransactionType.INCOME:
                income += amount
                delta = amount
            elif tx.transaction_type == Transaction.TransactionType.EXPENSE:
                expenses += amount
                delta = -amount
            else:
                # Business entries are restricted to income and expense, but
                # ignore anything else defensively.
                continue

            transaction_count += 1
            BusinessService._add_category(by_category, tx, amount)
            BusinessService._add_month(monthly, tx, delta, amount)

        net = income - expenses

        payload = {
            "business": {
                "id": business.id,
                "name": business.name,
                "currency": business.currency,
            },
            "date_from": date_from,
            "date_to": date_to,
            "currency": business.currency,
            "income": BusinessService._money(income),
            "expenses": BusinessService._money(expenses),
            "net": BusinessService._money(net),
            "transaction_count": transaction_count,
            "by_category": sorted(
                by_category.values(),
                key=lambda item: (
                    item["name"].lower(),
                    item["transaction_type"],
                ),
            ),
            "monthly": list(monthly.values()),
        }

        return BusinessService.finalize(payload)

    @staticmethod
    def _add_category(bucket, tx, amount):
        if tx.category_ref_id:
            key = (tx.category_ref_id, tx.transaction_type)
            label = tx.category_ref.name
            category_id = tx.category_ref_id
        else:
            label = (tx.category or "").strip()
            key = (label.lower(), tx.transaction_type)
            category_id = None

        if not label:
            label = "Uncategorized"

        entry = bucket.get(key)
        if entry is None:
            entry = {
                "category_id": category_id,
                "name": label,
                "transaction_type": tx.transaction_type,
                "total": Decimal("0"),
                "count": 0,
            }
            bucket[key] = entry

        entry["total"] += amount
        entry["count"] += 1

    @staticmethod
    def _add_month(bucket, tx, delta, amount):
        local_date = timezone.localtime(tx.transaction_date)
        key = local_date.strftime("%Y-%m")

        entry = bucket.get(key)
        if entry is None:
            entry = {
                "month": key,
                "income": Decimal("0"),
                "expenses": Decimal("0"),
                "net": Decimal("0"),
            }
            bucket[key] = entry

        if tx.transaction_type == Transaction.TransactionType.INCOME:
            entry["income"] += amount
        elif tx.transaction_type == Transaction.TransactionType.EXPENSE:
            entry["expenses"] += amount

        entry["net"] += delta

    @staticmethod
    def finalize(payload):
        """Convert Decimal values inside the performance payload to strings."""

        payload = dict(payload)

        for key in ("by_category", "monthly"):
            items = []
            for item in payload[key]:
                items.append({
                    field: (
                        BusinessService._money(value)
                        if isinstance(value, Decimal)
                        else value
                    )
                    for field, value in item.items()
                })
            payload[key] = items

        return payload
