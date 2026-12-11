from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from common.email import send_financial_reminder_email

from .models import (
    FinancialReminder,
    ReminderNotification,
    UserDevice,
)
from .serializers import FinancialReminderSerializer
from .services.cadence import (
    KIND_OVERDUE,
    KIND_UPCOMING,
    REASON_CADENCE_SKIP,
    REASON_DUE,
    REASON_OVERDUE_EXPIRED,
    REASON_WINDOW_NOT_STARTED,
    next_occurrence_date,
    notification_due_reason,
    overdue_day_due,
)
from .services.notification import (
    CHANNEL_EMAIL,
    CHANNEL_PUSH,
    get_notification_message,
    run_due_reminders,
    send_financial_reminder_notifications,
)

User = get_user_model()


class CadenceTests(SimpleTestCase):

    def test_overdue_cadence(self):
        due_days = {
            day
            for day in range(1, 36)
            if overdue_day_due(day)
        }

        self.assertEqual(
            due_days,
            {1, 3, 7, 14, 21, 28, 35},
        )

    def test_overdue_day_zero_is_not_due(self):
        self.assertFalse(overdue_day_due(0))

    def test_upcoming_window(self):
        payment_date = date(2026, 12, 15)

        reason, kind = notification_due_reason(
            payment_date=payment_date,
            remind_days_before=3,
            status=FinancialReminder.Status.PENDING,
            on_date=date(2026, 12, 11),
        )
        self.assertEqual(reason, REASON_WINDOW_NOT_STARTED)
        self.assertIsNone(kind)

        reason, kind = notification_due_reason(
            payment_date=payment_date,
            remind_days_before=3,
            status=FinancialReminder.Status.PENDING,
            on_date=date(2026, 12, 12),
        )
        self.assertEqual(reason, REASON_DUE)
        self.assertEqual(kind, KIND_UPCOMING)

        reason, kind = notification_due_reason(
            payment_date=payment_date,
            remind_days_before=3,
            status=FinancialReminder.Status.PENDING,
            on_date=date(2026, 12, 15),
        )
        self.assertEqual(reason, REASON_DUE)
        self.assertEqual(kind, KIND_UPCOMING)

    def test_overdue_cadence_reasons(self):
        reason, kind = notification_due_reason(
            payment_date=date(2026, 12, 7),
            remind_days_before=0,
            status=FinancialReminder.Status.PENDING,
            on_date=date(2026, 12, 10),
        )
        self.assertEqual(reason, REASON_DUE)
        self.assertEqual(kind, KIND_OVERDUE)

        reason, _kind = notification_due_reason(
            payment_date=date(2026, 12, 8),
            remind_days_before=0,
            status=FinancialReminder.Status.PENDING,
            on_date=date(2026, 12, 10),
        )
        self.assertEqual(reason, REASON_CADENCE_SKIP)

    def test_overdue_expiry(self):
        reason, _kind = notification_due_reason(
            payment_date=date(2026, 11, 12),
            remind_days_before=0,
            status=FinancialReminder.Status.PENDING,
            on_date=date(2026, 12, 10),
            max_overdue_days=20,
        )
        self.assertEqual(reason, REASON_OVERDUE_EXPIRED)

    def test_completed_is_not_due(self):
        reason, _kind = notification_due_reason(
            payment_date=date(2026, 12, 10),
            remind_days_before=0,
            status=FinancialReminder.Status.COMPLETED,
            on_date=date(2026, 12, 10),
        )
        self.assertEqual(reason, "not_pending")

    def test_next_daily(self):
        self.assertEqual(
            next_occurrence_date(
                date(2026, 12, 10),
                FinancialReminder.Recurrence.DAILY,
                date(2026, 12, 10),
            ),
            date(2026, 12, 11),
        )

    def test_next_weekly(self):
        self.assertEqual(
            next_occurrence_date(
                date(2026, 12, 10),
                FinancialReminder.Recurrence.WEEKLY,
                date(2026, 12, 10),
            ),
            date(2026, 12, 17),
        )

    def test_next_weekly_skips_into_the_future(self):
        self.assertEqual(
            next_occurrence_date(
                date(2026, 1, 1),
                FinancialReminder.Recurrence.WEEKLY,
                date(2026, 3, 1),
            ),
            date(2026, 3, 5),
        )

    def test_next_monthly_clamps_month_end(self):
        self.assertEqual(
            next_occurrence_date(
                date(2026, 1, 31),
                FinancialReminder.Recurrence.MONTHLY,
                date(2026, 1, 31),
            ),
            date(2026, 2, 28),
        )

    def test_next_monthly_keeps_original_day(self):
        self.assertEqual(
            next_occurrence_date(
                date(2026, 1, 31),
                FinancialReminder.Recurrence.MONTHLY,
                date(2026, 2, 28),
            ),
            date(2026, 3, 31),
        )

    def test_next_none(self):
        self.assertIsNone(
            next_occurrence_date(
                date(2026, 12, 10),
                FinancialReminder.Recurrence.NONE,
                date(2026, 12, 10),
            )
        )


class ReminderTestMixin:

    def create_user(self, email="user@example.com", phone="+250700000001"):
        return User.objects.create_user(
            email=email,
            password="pass12345",
            phone_number=phone,
            first_name="Test",
        )

    def create_reminder(self, user, *, days_from_today=0, **kwargs):
        defaults = {
            "user": user,
            "name": "Rent",
            "amount": Decimal("150000.00"),
            "payment_date": (
                timezone.localdate()
                + timedelta(days=days_from_today)
            ),
            "remind_days_before": 0,
            "recurrence": FinancialReminder.Recurrence.NONE,
            "status": FinancialReminder.Status.PENDING,
        }
        defaults.update(kwargs)
        return FinancialReminder.objects.create(**defaults)

    def create_device(self, user, token="ExponentPushToken[test]"):
        return UserDevice.objects.create(
            user=user,
            expo_push_token=token,
            platform="android",
            is_active=True,
        )


class NotificationSchedulingTests(
    ReminderTestMixin,
    TestCase,
):

    def setUp(self):
        self.user = self.create_user()

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_upcoming_sends_email_and_push(
        self,
        mock_email,
        mock_push,
    ):
        self.create_device(self.user)
        reminder = self.create_reminder(self.user)

        result = send_financial_reminder_notifications(reminder)

        self.assertTrue(result["sent"])
        self.assertTrue(result["results"][CHANNEL_EMAIL])
        self.assertTrue(result["results"][CHANNEL_PUSH])
        mock_email.assert_called_once()
        mock_push.assert_called_once()

        self.assertEqual(
            ReminderNotification.objects.count(),
            2,
        )

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_dedupe_same_day(self, mock_email, mock_push):
        self.create_device(self.user)
        reminder = self.create_reminder(self.user)

        send_financial_reminder_notifications(reminder)
        result = send_financial_reminder_notifications(reminder)

        self.assertFalse(result["sent"])
        mock_email.assert_called_once()
        mock_push.assert_called_once()
        self.assertEqual(
            ReminderNotification.objects.count(),
            2,
        )

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_two_devices_create_one_push_row(
        self,
        mock_email,
        mock_push,
    ):
        self.create_device(self.user, "ExponentPushToken[one]")
        self.create_device(self.user, "ExponentPushToken[two]")
        reminder = self.create_reminder(self.user)

        result = send_financial_reminder_notifications(reminder)

        self.assertTrue(result["results"][CHANNEL_PUSH])
        self.assertEqual(mock_push.call_count, 2)
        self.assertEqual(
            ReminderNotification.objects.filter(
                channel=CHANNEL_PUSH,
            ).count(),
            1,
        )

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_completed_is_skipped(self, mock_email, mock_push):
        self.create_device(self.user)
        reminder = self.create_reminder(
            self.user,
            status=FinancialReminder.Status.COMPLETED,
        )

        result = send_financial_reminder_notifications(reminder)

        self.assertFalse(result["sent"])
        self.assertEqual(result["reason"], "not_pending")
        mock_email.assert_not_called()
        mock_push.assert_not_called()

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_overdue_day_three_sends(
        self,
        mock_email,
        mock_push,
    ):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-3,
        )

        result = send_financial_reminder_notifications(
            reminder,
            channels=(CHANNEL_EMAIL,),
        )

        self.assertTrue(result["sent"])
        self.assertEqual(result["kind"], KIND_OVERDUE)
        mock_email.assert_called_once()

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_overdue_day_two_skips(
        self,
        mock_email,
        mock_push,
    ):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-2,
        )

        result = send_financial_reminder_notifications(
            reminder,
            channels=(CHANNEL_EMAIL,),
        )

        self.assertFalse(result["sent"])
        self.assertEqual(result["reason"], REASON_CADENCE_SKIP)
        mock_email.assert_not_called()

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_dry_run_sends_nothing(self, mock_email, mock_push):
        self.create_device(self.user)
        reminder = self.create_reminder(self.user)

        result = send_financial_reminder_notifications(
            reminder,
            dry_run=True,
        )

        self.assertTrue(result["sent"])
        mock_email.assert_not_called()
        mock_push.assert_not_called()
        self.assertEqual(ReminderNotification.objects.count(), 0)

    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_email_failure_releases_claim(self, mock_email):
        mock_email.side_effect = RuntimeError("SMTP down")

        reminder = self.create_reminder(self.user)

        result = send_financial_reminder_notifications(
            reminder,
            channels=(CHANNEL_EMAIL,),
        )

        self.assertFalse(result["sent"])
        self.assertIn("SMTP down", result["errors"][CHANNEL_EMAIL])
        self.assertEqual(
            ReminderNotification.objects.filter(
                channel=CHANNEL_EMAIL,
            ).count(),
            0,
        )

    def test_message_text(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-1,
        )
        self.assertIn(
            "overdue by 1 day",
            get_notification_message(reminder),
        )

        reminder = self.create_reminder(
            self.user,
            days_from_today=-3,
        )
        self.assertIn(
            "overdue by 3 days",
            get_notification_message(reminder),
        )


class RunDueRemindersTests(
    ReminderTestMixin,
    TestCase,
):

    def setUp(self):
        self.user = self.create_user()

    def test_overdue_is_included(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-3,
        )

        summary = run_due_reminders(dry_run=True)

        self.assertEqual(summary["checked"], 1)
        self.assertEqual(len(summary["sent"]), 1)
        self.assertEqual(
            summary["sent"][0]["reminder_id"],
            reminder.id,
        )
        self.assertEqual(summary["sent"][0]["kind"], KIND_OVERDUE)

    def test_completed_is_excluded(self):
        self.create_reminder(
            self.user,
            status=FinancialReminder.Status.COMPLETED,
        )

        summary = run_due_reminders(dry_run=True)

        self.assertEqual(summary["checked"], 0)
        self.assertEqual(summary["sent"], [])

    def test_user_filter(self):
        other = self.create_user(
            email="other@example.com",
            phone="+250700000002",
        )

        self.create_reminder(self.user)
        self.create_reminder(other)

        summary = run_due_reminders(
            user=self.user,
            dry_run=True,
        )

        self.assertEqual(summary["checked"], 1)

    def test_cadence_skip_is_reported(self):
        self.create_reminder(
            self.user,
            days_from_today=-2,
        )

        summary = run_due_reminders(dry_run=True)

        self.assertEqual(summary["sent"], [])
        self.assertEqual(len(summary["skipped"]), 1)
        self.assertEqual(
            summary["skipped"][0]["reason"],
            REASON_CADENCE_SKIP,
        )


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ReminderEmailTests(ReminderTestMixin, TestCase):

    def setUp(self):
        self.user = self.create_user()

    def test_overdue_email(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-3,
        )

        send_financial_reminder_email(reminder)

        self.assertEqual(len(mail.outbox), 1)

        message = mail.outbox[0]

        self.assertIn("Overdue Payment Reminder", message.subject)
        self.assertIn("3 days overdue", message.body)

        html = message.alternatives[0][0]
        self.assertIn("Overdue by 3 days", html)
        self.assertIn("7a271a", html)

    def test_upcoming_email(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=2,
            remind_days_before=2,
        )

        send_financial_reminder_email(reminder)

        message = mail.outbox[0]

        self.assertIn("Payment Reminder", message.subject)
        self.assertNotIn("Overdue", message.subject)
        self.assertIn("due in 2 days", message.body)


class ReminderApiTests(ReminderTestMixin, TestCase):

    def setUp(self):
        self.user = self.create_user()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_serializer_computed_fields(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-3,
        )

        data = FinancialReminderSerializer(reminder).data

        self.assertTrue(data["is_overdue"])
        self.assertEqual(data["days_overdue"], 3)
        self.assertEqual(data["days_until_due"], -3)

    def test_create_backdated_reminder(self):
        past = timezone.localdate() - timedelta(days=5)

        response = self.client.post(
            reverse("financial-reminder-list"),
            {
                "name": "Old debt",
                "amount": "50000.00",
                "payment_date": past.isoformat(),
                "remind_days_before": 0,
                "recurrence": FinancialReminder.Recurrence.NONE,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["is_overdue"])
        self.assertEqual(response.data["days_overdue"], 5)

        reminder = FinancialReminder.objects.get(
            pk=response.data["id"],
        )
        self.assertEqual(reminder.payment_date, past)
        self.assertEqual(reminder.user, self.user)

    def test_complete_creates_next_occurrence(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-2,
            recurrence=FinancialReminder.Recurrence.WEEKLY,
        )

        response = self.client.post(
            reverse(
                "financial-reminder-complete",
                args=[reminder.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])

        reminder.refresh_from_db()
        self.assertEqual(
            reminder.status,
            FinancialReminder.Status.COMPLETED,
        )

        next_occurrence = FinancialReminder.objects.get(
            generated_from=reminder,
        )

        self.assertEqual(
            next_occurrence.payment_date,
            reminder.payment_date + timedelta(days=7),
        )
        self.assertEqual(
            next_occurrence.status,
            FinancialReminder.Status.PENDING,
        )
        self.assertEqual(
            response.data["next_occurrence"]["id"],
            next_occurrence.id,
        )

    def test_complete_is_idempotent(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-2,
            recurrence=FinancialReminder.Recurrence.WEEKLY,
        )

        url = reverse(
            "financial-reminder-complete",
            args=[reminder.id],
        )

        first = self.client.post(url)
        second = self.client.post(url)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            FinancialReminder.objects.filter(
                generated_from=reminder,
            ).count(),
            1,
        )
        self.assertEqual(
            first.data["next_occurrence"]["id"],
            second.data["next_occurrence"]["id"],
        )

    def test_complete_non_recurring(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-1,
        )

        response = self.client.post(
            reverse(
                "financial-reminder-complete",
                args=[reminder.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["next_occurrence"])
        self.assertEqual(
            FinancialReminder.objects.filter(
                generated_from=reminder,
            ).count(),
            0,
        )

    def test_reopen_removes_generated_next(self):
        reminder = self.create_reminder(
            self.user,
            days_from_today=-2,
            recurrence=FinancialReminder.Recurrence.WEEKLY,
        )

        complete_url = reverse(
            "financial-reminder-complete",
            args=[reminder.id],
        )
        reopen_url = reverse(
            "financial-reminder-reopen",
            args=[reminder.id],
        )

        self.client.post(complete_url)
        response = self.client.post(reopen_url)

        self.assertEqual(response.status_code, 200)

        reminder.refresh_from_db()
        self.assertEqual(
            reminder.status,
            FinancialReminder.Status.PENDING,
        )
        self.assertEqual(
            FinancialReminder.objects.filter(
                generated_from=reminder,
            ).count(),
            0,
        )

    def test_reopen_pending_is_idempotent(self):
        reminder = self.create_reminder(self.user)

        response = self.client.post(
            reverse(
                "financial-reminder-reopen",
                args=[reminder.id],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "already pending",
            response.data["message"],
        )

    @patch(
        "reminders.services.notification."
        "send_expo_push_notification"
    )
    @patch(
        "reminders.services.notification."
        "send_financial_reminder_email"
    )
    def test_sync_reports_overdue(self, mock_email, mock_push):
        self.create_reminder(self.user, days_from_today=-5)

        response = self.client.post(
            reverse("financial-reminder-sync")
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertEqual(
            response.data["data"]["overdue"]["count"],
            1,
        )
        self.assertEqual(
            response.data["data"]["overdue"]["total"],
            "150000.00",
        )
        mock_push.assert_not_called()


class RunRemindersTaskTests(ReminderTestMixin, TestCase):

    def setUp(self):
        self.user = self.create_user()
        self.client = APIClient()
        self.url = reverse("run-reminders-task")

    def test_missing_token_is_rejected(self):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_wrong_token_is_rejected(self):
        response = self.client.post(
            self.url,
            {},
            format="json",
            HTTP_X_TASK_TOKEN="wrong",
        )

        self.assertEqual(response.status_code, 403)

    @override_settings(REMINDER_TASK_TOKEN="secret-token")
    def test_dry_run_with_token(self):
        self.create_reminder(self.user, days_from_today=-3)

        response = self.client.post(
            self.url,
            {"dry_run": True},
            format="json",
            HTTP_X_TASK_TOKEN="secret-token",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertTrue(response.data["data"]["dry_run"])
        self.assertEqual(
            response.data["data"]["sent"][0]["kind"],
            KIND_OVERDUE,
        )

    @override_settings(REMINDER_TASK_TOKEN="secret-token")
    def test_invalid_date(self):
        response = self.client.post(
            self.url,
            {"date": "not-a-date"},
            format="json",
            HTTP_X_TASK_TOKEN="secret-token",
        )

        self.assertEqual(response.status_code, 400)
