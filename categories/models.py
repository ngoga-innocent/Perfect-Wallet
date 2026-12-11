from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Category(models.Model):
    class TransactionType(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"
        BOTH = "both", "Income and expense"

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="transaction_categories",
    )
    name = models.CharField(max_length=100)
    default_description = models.CharField(max_length=255, blank=True)
    transaction_type = models.CharField(
        max_length=20,
        choices=TransactionType.choices,
        default=TransactionType.BOTH,
    )
    icon = models.CharField(max_length=50, blank=True)
    color = models.CharField(max_length=7, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "user",
                name="unique_category_name_per_user",
            )
        ]
        indexes = [
            models.Index(
                fields=["user", "is_active", "transaction_type"],
                name="category_user_active_type",
            )
        ]

    def __str__(self):
        return self.name
