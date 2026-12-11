from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from Accounts.models import Account
from transactions.models import Transaction

from .models import Loan
from .services import LoanService

User = get_user_model()


class LoanServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="loans@example.com",
            password="StrongPass!234",
        )
        self.account = Account.objects.create(
            owner=self.user,
            name="Bank",
            account_type=Account.AccountType.BANK,
            balance=Decimal("1000.00"),
        )

    def test_repayment_uses_an_aware_transaction_timestamp(self):
        loan = LoanService.create_loan(
            user=self.user,
            validated_data={
                "person": "Alice",
                "loan_type": Loan.LoanType.BORROWED,
                "principal_amount": Decimal("500.00"),
                "currency": "RWF",
                "account": self.account,
            },
        )

        payment_date = date(2026, 2, 1)
        LoanService.record_payment(
            user=self.user,
            loan=loan,
            amount=Decimal("100.00"),
            account=self.account,
            payment_date=payment_date,
        )

        repayment = Transaction.objects.get(
            loan=loan,
            loan_transaction_type=Transaction.LoanTransactionType.REPAYMENT,
        )
        self.assertTrue(timezone.is_aware(repayment.transaction_date))
        self.assertEqual(
            timezone.localdate(repayment.transaction_date),
            payment_date,
        )
        self.assertEqual(loan.remaining_amount, Decimal("400.00"))
