from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from Accounts.models import Account
from transactions.models import Transaction

from .models import Category

User = get_user_model()


class CategoryApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="categories@example.com",
            password="StrongPass!234",
        )
        self.other_user = User.objects.create_user(
            email="other-categories@example.com",
            password="StrongPass!234",
        )
        self.client.force_authenticate(self.user)

    def test_create_category(self):
        response = self.client.post(
            "/api/categories/",
            {
                "name": "Inventory",
                "default_description": "Stock purchases",
                "transaction_type": "expense",
                "icon": "package",
                "color": "#0b5d4a",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Inventory")
        self.assertEqual(response.data["default_description"], "Stock purchases")
        self.assertEqual(response.data["color"], "#0B5D4A")
        self.assertEqual(
            Category.objects.get(id=response.data["id"]).user,
            self.user,
        )

    def test_duplicate_names_are_case_insensitive(self):
        Category.objects.create(user=self.user, name="Food")

        response = self.client.post(
            "/api/categories/",
            {"name": "food"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data["errors"])

    def test_list_is_user_scoped_and_filterable(self):
        income = Category.objects.create(
            user=self.user,
            name="Salary",
            transaction_type=Category.TransactionType.INCOME,
        )
        Category.objects.create(
            user=self.user,
            name="Rent",
            transaction_type=Category.TransactionType.EXPENSE,
            is_active=False,
        )
        Category.objects.create(
            user=self.other_user,
            name="Private category",
            transaction_type=Category.TransactionType.INCOME,
        )

        response = self.client.get(
            "/api/categories/?transaction_type=income&is_active=true"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], income.id)

    def test_delete_deactivates_and_patch_reactivates(self):
        category = Category.objects.create(user=self.user, name="Transport")

        delete_response = self.client.delete(
            f"/api/categories/{category.id}/"
        )
        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        category.refresh_from_db()
        self.assertFalse(category.is_active)

        reactivate_response = self.client.patch(
            f"/api/categories/{category.id}/",
            {"is_active": True},
            format="json",
        )
        self.assertEqual(reactivate_response.status_code, status.HTTP_200_OK)
        category.refresh_from_db()
        self.assertTrue(category.is_active)

    def test_rename_updates_existing_transaction_category_text(self):
        account = Account.objects.create(
            owner=self.user,
            name="Rename Cash",
            account_type=Account.AccountType.CASH,
        )
        category = Category.objects.create(user=self.user, name="Food")
        transaction = Transaction.objects.create(
            user=self.user,
            account=account,
            transaction_type=Transaction.TransactionType.EXPENSE,
            amount="10.00",
            category="Food",
            category_ref=category,
        )

        response = self.client.patch(
            f"/api/categories/{category.id}/",
            {"name": "Groceries"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        transaction.refresh_from_db()
        self.assertEqual(transaction.category, "Groceries")
        self.assertEqual(transaction.category_ref, category)


class TransactionCategoryTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="transaction-categories@example.com",
            password="StrongPass!234",
        )
        self.other_user = User.objects.create_user(
            email="other-transaction-categories@example.com",
            password="StrongPass!234",
        )
        self.account = Account.objects.create(
            owner=self.user,
            name="Business Cash",
            account_type=Account.AccountType.CASH,
            balance="10000.00",
        )
        self.category = Category.objects.create(
            user=self.user,
            name="Inventory",
            default_description="Stock purchases",
            transaction_type=Category.TransactionType.EXPENSE,
        )
        self.client.force_authenticate(self.user)

    def create_transaction(self, **overrides):
        payload = {
            "account": self.account.id,
            "transaction_type": "expense",
            "amount": "100.00",
            "category_id": self.category.id,
            "description": "",
            "transaction_date": "2026-01-15T10:30:00+00:00",
        }
        payload.update(overrides)
        return self.client.post("/api/transactions/", payload, format="json")

    def test_transaction_uses_category_name_and_default_description(self):
        response = self.create_transaction()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        transaction = Transaction.objects.get(id=response.data["data"]["id"])
        self.assertEqual(transaction.category_ref, self.category)
        self.assertEqual(transaction.category, "Inventory")
        self.assertEqual(transaction.description, "Stock purchases")

    def test_custom_description_is_preserved(self):
        response = self.create_transaction(description="Emergency stock")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        transaction = Transaction.objects.get(id=response.data["data"]["id"])
        self.assertEqual(transaction.description, "Emergency stock")

    def test_rejects_other_users_and_inactive_categories(self):
        other_category = Category.objects.create(
            user=self.other_user,
            name="Private",
            transaction_type=Category.TransactionType.EXPENSE,
        )
        other_response = self.create_transaction(category_id=other_category.id)
        self.assertEqual(other_response.status_code, status.HTTP_400_BAD_REQUEST)

        self.category.is_active = False
        self.category.save(update_fields=["is_active", "updated_at"])
        inactive_response = self.create_transaction()
        self.assertEqual(inactive_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rejects_incompatible_transaction_type(self):
        response = self.create_transaction(transaction_type="income")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category_id", response.data["errors"])

    def test_filter_transactions_by_category_id(self):
        Transaction.objects.create(
            user=self.user,
            account=self.account,
            transaction_type=Transaction.TransactionType.EXPENSE,
            amount="25.00",
            category=self.category.name,
            category_ref=self.category,
        )
        Transaction.objects.create(
            user=self.user,
            account=self.account,
            transaction_type=Transaction.TransactionType.EXPENSE,
            amount="30.00",
            category="Other",
        )

        response = self.client.get(
            f"/api/transactions/?category_id={self.category.id}"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["category_id"],
            self.category.id,
        )

    def test_legacy_category_string_remains_supported(self):
        response = self.client.post(
            "/api/transactions/",
            {
                "account": self.account.id,
                "transaction_type": "expense",
                "amount": "100.00",
                "category": "Legacy category",
                "description": "Legacy description",
                "transaction_date": "2026-01-15T10:30:00+00:00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        transaction = Transaction.objects.get(id=response.data["data"]["id"])
        self.assertIsNone(transaction.category_ref)
        self.assertEqual(transaction.category, "Legacy category")

    def test_update_can_change_category_and_keeps_description(self):
        self.create_transaction(description="Emergency stock")
        transaction = Transaction.objects.get(category_ref=self.category)

        new_category = Category.objects.create(
            user=self.user,
            name="Supplier payment",
            default_description="Paid supplier",
            transaction_type=Category.TransactionType.EXPENSE,
        )

        response = self.client.patch(
            f"/api/transactions/{transaction.id}/",
            {"category_id": new_category.id},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        transaction.refresh_from_db()
        self.assertEqual(transaction.category_ref, new_category)
        self.assertEqual(transaction.category, "Supplier payment")
        self.assertEqual(transaction.description, "Emergency stock")

    def test_update_to_transfer_rejects_attached_category(self):
        self.create_transaction()
        transaction = Transaction.objects.get(category_ref=self.category)
        destination = Account.objects.create(
            owner=self.user,
            name="Savings",
            account_type=Account.AccountType.CASH,
            balance="5000.00",
        )

        response = self.client.patch(
            f"/api/transactions/{transaction.id}/",
            {
                "transaction_type": "transfer",
                "destination_account": destination.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category_id", response.data["errors"])

    def test_clearing_category_clears_legacy_name(self):
        self.create_transaction()
        transaction = Transaction.objects.get(category_ref=self.category)

        response = self.client.patch(
            f"/api/transactions/{transaction.id}/",
            {"category_id": None},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        transaction.refresh_from_db()
        self.assertIsNone(transaction.category_ref)
        self.assertEqual(transaction.category, "")
