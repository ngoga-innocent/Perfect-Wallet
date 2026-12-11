from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from Accounts.models import Account

from .models import Transaction

User = get_user_model()


class TransactionSoftDeleteTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="transactions@example.com",
            password="StrongPass!234",
        )
        self.account = Account.objects.create(
            owner=self.user,
            name="Cash",
            account_type=Account.AccountType.CASH,
        )
        self.client.force_authenticate(self.user)

    def test_soft_delete_reverses_balance_and_retains_record(self):
        create_response = self.client.post(
            "/api/transactions/",
            {
                "account": self.account.id,
                "transaction_type": "income",
                "amount": "100.00",
                "category": "Salary",
                "description": "Monthly salary",
                "transaction_date": "2026-01-15T10:30:00+00:00",
            },
            format="json",
        )
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)

        transaction_id = create_response.data["data"]["id"]
        transaction = Transaction.objects.get(id=transaction_id)
        self.assertEqual(transaction.transaction_date.year, 2026)
        self.assertEqual(transaction.transaction_date.month, 1)
        self.assertEqual(transaction.transaction_date.day, 15)

        self.account.refresh_from_db()
        self.assertEqual(str(self.account.balance), "100.00")

        delete_response = self.client.delete(
            f"/api/transactions/{transaction_id}/"
        )
        self.assertEqual(delete_response.status_code, status.HTTP_200_OK)

        self.account.refresh_from_db()
        self.assertEqual(str(self.account.balance), "0.00")
        self.assertFalse(Transaction.objects.filter(id=transaction_id).exists())
        self.assertIsNotNone(
            Transaction.all_objects.get(id=transaction_id).deleted_at
        )
