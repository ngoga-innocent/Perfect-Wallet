from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Account

User = get_user_model()


class AccountSoftDeleteTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="account@example.com",
            password="StrongPass!234",
        )
        self.account = Account.objects.create(
            owner=self.user,
            name="Main account",
            account_type=Account.AccountType.BANK,
        )
        self.client.force_authenticate(self.user)

    def test_delete_soft_deletes_and_hides_account(self):
        response = self.client.delete(f"/api/accounts/{self.account.id}/")

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Account.objects.filter(id=self.account.id).exists())

        deleted_account = Account.all_objects.get(id=self.account.id)
        self.assertIsNotNone(deleted_account.deleted_at)
        self.assertFalse(deleted_account.is_active)
