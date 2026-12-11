from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from Accounts.models import Account
from categories.models import Category
from transactions.models import Transaction

from .models import Business

User = get_user_model()


class BusinessApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="business@example.com",
            password="StrongPass!234",
        )
        self.other_user = User.objects.create_user(
            email="other-business@example.com",
            password="StrongPass!234",
        )
        self.client.force_authenticate(self.user)

        self.account = Account.objects.create(
            owner=self.user,
            name="Momo",
            account_type=Account.AccountType.MOBILE_MONEY,
            currency="RWF",
            balance=Decimal("100000.00"),
        )
        self.account2 = Account.objects.create(
            owner=self.user,
            name="Bank",
            account_type=Account.AccountType.BANK,
            currency="RWF",
            balance=Decimal("50000.00"),
        )
        self.other_account = Account.objects.create(
            owner=self.other_user,
            name="Other",
            account_type=Account.AccountType.CASH,
            currency="RWF",
            balance=Decimal("10000.00"),
        )

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------

    def create_business(self, name="Moto", currency="RWF", **extra):
        payload = {"name": name, "currency": currency, **extra}
        return self.client.post(
            "/api/businesses/",
            payload,
            format="json",
        )

    def create_transaction(self, business=None, **overrides):
        payload = {
            "account": self.account.id,
            "transaction_type": "income",
            "amount": "100.00",
            "description": "Sale",
        }
        if business is not None:
            payload["business"] = business.id
        payload.update(overrides)

        return self.client.post(
            "/api/transactions/",
            payload,
            format="json",
        )

    def performance(self, business, **params):
        return self.client.get(
            f"/api/businesses/{business.id}/performance/",
            params,
        )

    def business_balance(self, business):
        response = self.client.get(f"/api/businesses/{business.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data["balance"]

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    def test_create_business(self):
        response = self.create_business(
            description="Driver lending",
            industry="Transport",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Moto")
        self.assertEqual(response.data["currency"], "RWF")
        self.assertEqual(response.data["industry"], "Transport")
        self.assertEqual(response.data["balance"], "0.00")
        self.assertEqual(response.data["transaction_count"], 0)

    def test_business_list_is_scoped_to_the_owner(self):
        Business.objects.create(
            owner=self.other_user,
            name="Other Shop",
            currency="RWF",
        )
        self.create_business(name="Moto")

        response = self.client.get("/api/businesses/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [item["name"] for item in response.data["results"]]
        self.assertEqual(names, ["Moto"])

    def test_other_user_cannot_retrieve_business(self):
        business = Business.objects.create(
            owner=self.other_user,
            name="Other Shop",
            currency="RWF",
        )

        response = self.client.get(f"/api/businesses/{business.id}/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_business_name_is_required_and_unique(self):
        self.create_business(name="Moto")

        duplicate = self.create_business(name="moto")
        blank = self.create_business(name="   ")

        self.assertEqual(
            duplicate.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("name", duplicate.data["errors"])

        self.assertEqual(blank.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", blank.data["errors"])

    def test_update_business(self):
        response = self.create_business()
        business_id = response.data["id"]

        response = self.client.patch(
            f"/api/businesses/{business_id}/",
            {"name": "Moto Express", "description": "Updated"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Moto Express")
        self.assertEqual(response.data["description"], "Updated")

    def test_delete_deactivates_business_instead_of_removing_it(self):
        response = self.create_business()
        business_id = response.data["id"]

        delete_response = self.client.delete(
            f"/api/businesses/{business_id}/"
        )
        self.assertEqual(
            delete_response.status_code,
            status.HTTP_200_OK,
        )

        listing = self.client.get("/api/businesses/")
        self.assertEqual(len(listing.data["results"]), 1)
        self.assertEqual(listing.data["results"][0]["id"], business_id)
        self.assertFalse(listing.data["results"][0]["is_active"])

        business = Business.objects.get(pk=business_id)
        self.assertFalse(business.is_active)

    def test_deactivated_business_can_be_reactivated(self):
        response = self.create_business()
        business_id = response.data["id"]

        self.client.delete(f"/api/businesses/{business_id}/")

        response = self.client.patch(
            f"/api/businesses/{business_id}/",
            {"is_active": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])

    def test_deactivated_business_keeps_transactions_and_balance(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="500.00",
        )
        self.create_transaction(
            business=business,
            transaction_type="expense",
            amount="200.00",
        )

        self.client.delete(f"/api/businesses/{business.id}/")

        detail = self.client.get(f"/api/businesses/{business.id}/")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["balance"], "300.00")
        self.assertEqual(detail.data["transaction_count"], 2)

        history = self.client.get(
            f"/api/businesses/{business.id}/transactions/"
        )
        self.assertEqual(history.data["count"], 2)

    def test_inactive_business_name_stays_reserved(self):
        response = self.create_business(name="Moto")
        business_id = response.data["id"]

        self.client.delete(f"/api/businesses/{business_id}/")

        duplicate = self.create_business(name="moto")

        self.assertEqual(
            duplicate.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("name", duplicate.data["errors"])

    # ------------------------------------------------------------
    # Business entries (income / expense)
    # ------------------------------------------------------------

    def test_income_updates_account_and_business_balance(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        response = self.create_transaction(
            business=business,
            transaction_type="income",
            amount="5000.00",
            description="Driver repayment",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["business"], business.id)
        self.assertEqual(response.data["data"]["business_name"], "Moto")

        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("105000.00"))
        self.assertEqual(self.business_balance(business), "5000.00")

    def test_expense_updates_account_and_business_balance(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        response = self.create_transaction(
            business=business,
            transaction_type="expense",
            amount="20000.00",
            description="Driver advance",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("80000.00"))
        self.assertEqual(self.business_balance(business), "-20000.00")

    def test_business_balance_is_income_minus_expenses(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(
            business=business,
            transaction_type="expense",
            amount="20000.00",
            description="Driver advance",
        )
        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="5000.00",
            description="Daily repayment",
        )
        self.create_transaction(
            business=business,
            transaction_type="expense",
            amount="3000.00",
            description="Fuel",
            account=self.account2.id,
        )

        self.assertEqual(self.business_balance(business), "-18000.00")

        detail = self.client.get(f"/api/businesses/{business.id}/")
        self.assertEqual(detail.data["transaction_count"], 3)

    def test_personal_transactions_do_not_affect_business(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(
            business=None,
            transaction_type="income",
            amount="9000.00",
            description="Personal",
        )

        self.assertEqual(self.business_balance(business), "0.00")

        result = self.client.get(
            f"/api/businesses/{business.id}/transactions/"
        )
        self.assertEqual(result.data["count"], 0)

    def test_cannot_use_another_users_business(self):
        business = Business.objects.create(
            owner=self.other_user,
            name="Other Shop",
            currency="RWF",
        )

        response = self.create_transaction(business=business)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data["errors"])

    def test_cannot_use_inactive_business(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )
        business.is_active = False
        business.save(update_fields=["is_active"])

        response = self.create_transaction(business=business)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data["errors"])

    def test_business_is_only_allowed_on_income_and_expense(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        response = self.create_transaction(
            business=business,
            transaction_type="transfer",
            destination_account=self.account2.id,
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data["errors"])

    def test_account_currency_must_match_business(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )
        usd_account = Account.objects.create(
            owner=self.user,
            name="USD",
            account_type=Account.AccountType.BANK,
            currency="USD",
            balance=Decimal("1000.00"),
        )

        response = self.create_transaction(
            business=business,
            account=usd_account.id,
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data["errors"])

    def test_business_filter_on_transactions_endpoint(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(business=business, amount="500.00")
        self.create_transaction(business=None, amount="25.00")

        result = self.client.get(
            f"/api/transactions/?business={business.id}"
        )

        self.assertEqual(result.status_code, status.HTTP_200_OK)
        self.assertEqual(len(result.data["results"]), 1)
        self.assertEqual(
            result.data["results"][0]["business"],
            business.id,
        )

    def test_business_transactions_action(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="500.00",
            description="Sale",
        )
        self.create_transaction(
            business=business,
            transaction_type="expense",
            amount="200.00",
            description="Stock",
        )
        self.create_transaction(
            business=None,
            transaction_type="income",
            amount="999.00",
            description="Personal",
        )

        result = self.client.get(
            f"/api/businesses/{business.id}/transactions/"
        )

        self.assertEqual(result.status_code, status.HTTP_200_OK)
        self.assertEqual(result.data["count"], 2)
        types = {
            row["transaction_type"] for row in result.data["results"]
        }
        self.assertEqual(types, {"income", "expense"})

    def test_deleting_business_entry_reverses_balance(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        created = self.create_transaction(
            business=business,
            transaction_type="income",
            amount="500.00",
        )
        transaction_id = created.data["data"]["id"]

        deleted = self.client.delete(
            f"/api/transactions/{transaction_id}/"
        )
        self.assertEqual(deleted.status_code, status.HTTP_200_OK)

        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("100000.00"))
        self.assertEqual(self.business_balance(business), "0.00")

    # ------------------------------------------------------------
    # Performance
    # ------------------------------------------------------------

    def test_performance_income_expenses_and_net(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        category = Category.objects.create(
            user=self.user,
            name="Sales",
            transaction_type=Category.TransactionType.INCOME,
        )

        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="500.00",
            description="Sale",
            category_id=category.id,
        )
        self.create_transaction(
            business=business,
            transaction_type="expense",
            amount="200.00",
            description="Stock",
        )

        result = self.performance(business)

        self.assertEqual(result.status_code, status.HTTP_200_OK)
        data = result.data["data"]

        self.assertEqual(data["income"], "500.00")
        self.assertEqual(data["expenses"], "200.00")
        self.assertEqual(data["net"], "300.00")
        self.assertEqual(data["transaction_count"], 2)

        category_row = next(
            row
            for row in data["by_category"]
            if row["name"] == "Sales"
        )
        self.assertEqual(category_row["total"], "500.00")
        self.assertEqual(category_row["transaction_type"], "income")

    def test_performance_respects_date_filters(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="500.00",
            description="January sale",
            transaction_date="2026-01-15T12:00:00Z",
        )
        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="700.00",
            description="February sale",
            transaction_date="2026-02-15T12:00:00Z",
        )

        data = self.performance(
            business,
            date_from="2026-02-01",
            date_to="2026-02-28",
        ).data["data"]

        self.assertEqual(data["income"], "700.00")
        self.assertEqual(data["transaction_count"], 1)
        self.assertEqual(data["monthly"][0]["month"], "2026-02")

    def test_performance_filters_by_account(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="500.00",
            account=self.account.id,
        )
        self.create_transaction(
            business=business,
            transaction_type="income",
            amount="300.00",
            account=self.account2.id,
        )

        data = self.performance(
            business,
            account=self.account2.id,
        ).data["data"]

        self.assertEqual(data["income"], "300.00")
        self.assertEqual(data["transaction_count"], 1)

    def test_performance_rejects_invalid_dates(self):
        business = Business.objects.get(
            pk=self.create_business().data["id"]
        )

        result = self.performance(business, date_from="not-a-date")

        self.assertEqual(
            result.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("date_from", result.data["errors"])
