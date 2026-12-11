# transactions/models.py

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class ActiveTransactionManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class Transaction(models.Model):
    class TransactionType(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"
        TRANSFER = "transfer", "Transfer"
        LOAN = "loan", "Loan"

    class LoanTransactionType(models.TextChoices):
        INITIAL = "initial", "Initial Loan"
        REPAYMENT = "repayment", "Loan Repayment"

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    account = models.ForeignKey(
        "Accounts.Account",
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    destination_account = models.ForeignKey(
        "Accounts.Account",
        on_delete=models.PROTECT,
        related_name="incoming_transfers",
        null=True,
        blank=True,
    )
    loan = models.ForeignKey(
        "loans.Loan",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transactions",
    )
    loan_transaction_type = models.CharField(
        max_length=20,
        choices=LoanTransactionType.choices,
        null=True,
        blank=True,
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=TransactionType.choices,
    )
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    description = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=100, blank=True)
    category_ref = models.ForeignKey(
        "categories.Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        db_column="category_id",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
    )
    transaction_date = models.DateTimeField(default=timezone.now)
    deleted_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveTransactionManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ["-transaction_date", "-created_at"]
        default_manager_name = "objects"
        base_manager_name = "all_objects"
        indexes = [
            models.Index(fields=["user", "-transaction_date"]),
            models.Index(fields=["account", "-transaction_date"]),
            models.Index(fields=["transaction_type", "-transaction_date"]),
            models.Index(
                fields=["user", "deleted_at", "-transaction_date"],
                name="tx_user_deleted_date_idx",
            ),
            models.Index(
                fields=["user", "category_ref"],
                name="tx_user_category_idx",
            ),
            models.Index(
                fields=["business", "-transaction_date"],
                name="tx_business_date_idx",
            ),
        ]

    def __str__(self):
        return f"{self.transaction_type} - {self.amount} - {self.account}"

    def soft_delete(self):
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at", "updated_at"])
