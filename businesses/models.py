from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Business(models.Model):
    """
    A user-owned business wallet.

    A business behaves like a personal account: it has its own income and
    expense entries and its balance is derived from them. Every business
    entry selects a real account so the money movement is also reflected in
    that account's balance and history.
    """

    id = models.BigAutoField(primary_key=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="businesses",
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    industry = models.CharField(max_length=100, blank=True, default="")
    currency = models.CharField(max_length=3, default="RWF")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "owner",
                name="unique_business_name_per_owner",
            )
        ]
        indexes = [
            models.Index(
                fields=["owner", "is_active"],
                name="business_owner_active_idx",
            ),
        ]

    def __str__(self):
        return self.name
