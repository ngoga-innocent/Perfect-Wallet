import requests

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from common.email import send_financial_reminder_email

from ..models import (
    FinancialReminder,
    ReminderNotification,
    UserDevice,
)
from .cadence import (
    KIND_OVERDUE,
    REASON_CADENCE_SKIP,
    REASON_DUE,
    days_overdue as calculate_days_overdue,
    days_until_due as calculate_days_until_due,
    notification_due_reason,
    notification_kind,
)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"

# Upper bound for loading upcoming reminders. Reminders due further away
# than this are picked up as they get closer.
UPCOMING_LOOKAHEAD_DAYS = 365

CHANNEL_EMAIL = ReminderNotification.Channel.EMAIL
CHANNEL_PUSH = ReminderNotification.Channel.PUSH


def send_expo_push_notification(
    *,
    token,
    title,
    body,
    data=None,
):
    payload = {
        "to": token,
        "sound": "default",
        "title": title,
        "body": body,
        "data": data or {},
        # Android 8+ requires a channel; this matches the "default"
        # channel the app creates in constants/notification.ts and the
        # expo-notifications plugin's defaultChannel.
        "channelId": "default",
        # Ask FCM to deliver promptly (not batched/dozed).
        "priority": "high",
    }

    response = requests.post(
        EXPO_PUSH_URL,
        json=payload,
        timeout=10,
    )

    response.raise_for_status()

    result = response.json()

    # Expo normally returns a response containing "data".
    tickets = result.get("data", [])

    if not tickets:
        raise RuntimeError(
            "Expo returned an empty push notification response."
        )

    ticket = tickets[0]

    if ticket.get("status") != "ok":
        error = ticket.get("details", {}).get(
            "error",
            "Unknown Expo push error.",
        )

        raise RuntimeError(
            f"Expo push notification failed: {error}"
        )

    return result


def get_notification_message(reminder, notification_date=None):
    today = notification_date or timezone.localdate()

    days_remaining = calculate_days_until_due(
        reminder.payment_date,
        today,
    )

    amount = f"{reminder.amount:,.2f} RWF"

    if days_remaining < 0:
        return (
            f"{reminder.name} of {amount} is overdue by "
            f"{abs(days_remaining)} "
            f"day{'s' if abs(days_remaining) != 1 else ''}."
        )

    if days_remaining == 0:
        return f"{reminder.name} of {amount} is due today."

    if days_remaining == 1:
        return f"{reminder.name} of {amount} is due tomorrow."

    return (
        f"{reminder.name} of {amount} is due in "
        f"{days_remaining} days."
    )


def get_push_title(reminder, notification_date=None):
    today = notification_date or timezone.localdate()

    kind = notification_kind(
        reminder.payment_date,
        today,
    )

    if kind == KIND_OVERDUE:
        return "Overdue Payment Reminder"

    return "P Cash Flow Reminder"


def _claim_notification(reminder, notification_date, channel):
    """Create the dedupe row before sending.

    Returns ``(claim, created)``. ``created`` is False when another
    runner (cron, app sync, retry) already handled this reminder/channel
    for the day.
    """

    return ReminderNotification.objects.get_or_create(
        reminder=reminder,
        notification_date=notification_date,
        channel=channel,
        defaults={"user": reminder.user},
    )


def _send_email_channel(reminder, notification_date, dry_run):
    if not reminder.user.email:
        return False, "no_email", None

    if dry_run:
        return True, None, None

    claim, created = _claim_notification(
        reminder,
        notification_date,
        CHANNEL_EMAIL,
    )

    if not created:
        return False, "already_sent", None

    try:
        send_financial_reminder_email(
            reminder=reminder,
            on_date=notification_date,
        )
    except Exception as exc:
        # Release the claim so a later run can retry.
        claim.delete()
        return False, None, str(exc)

    return True, None, None


def _send_push_channel(
    reminder,
    notification_date,
    dry_run,
):
    devices = list(
        UserDevice.objects.filter(
            user=reminder.user,
            is_active=True,
        )
    )

    if not devices:
        return False, "no_devices", None

    if dry_run:
        return True, None, None

    claim, created = _claim_notification(
        reminder,
        notification_date,
        CHANNEL_PUSH,
    )

    if not created:
        return False, "already_sent", None

    sent_any = False
    errors = []

    for device in devices:
        try:
            send_expo_push_notification(
                token=device.expo_push_token,
                title=get_push_title(
                    reminder,
                    notification_date,
                ),
                body=get_notification_message(
                    reminder,
                    notification_date,
                ),
                data={
                    "type": "financial_reminder",
                    "reminder_id": reminder.id,
                    "url": (
                        "/(tabs)/more/financial-calendar"
                        f"?reminderId={reminder.id}"
                    ),
                },
            )

            sent_any = True

        except Exception as exc:
            errors.append(str(exc))

    if not sent_any:
        # Release the claim so a later run can retry.
        claim.delete()
        return (
            False,
            None,
            "; ".join(errors) or "Push notification failed.",
        )

    return True, None, ("; ".join(errors) if errors else None)


def _empty_channel_results():
    return {
        CHANNEL_EMAIL: False,
        CHANNEL_PUSH: False,
    }


def send_financial_reminder_notifications(
    reminder,
    notification_date=None,
    *,
    channels=None,
    dry_run=False,
    max_overdue_days=None,
):
    """Send the notifications due for one reminder on one date.

    Returns a dict with ``sent``, ``reason``, ``kind``, ``results``,
    ``skipped`` and ``errors``.
    """

    if channels is None:
        channels = (CHANNEL_EMAIL, CHANNEL_PUSH)

    if max_overdue_days is None:
        max_overdue_days = getattr(
            settings,
            "REMINDER_OVERDUE_MAX_DAYS",
            0,
        )

    today = notification_date or timezone.localdate()

    result = {
        "sent": False,
        "reason": None,
        "kind": None,
        "results": _empty_channel_results(),
        "skipped": {
            CHANNEL_EMAIL: None,
            CHANNEL_PUSH: None,
        },
        "errors": {
            CHANNEL_EMAIL: None,
            CHANNEL_PUSH: None,
        },
        "dry_run": dry_run,
    }

    reason, kind = notification_due_reason(
        payment_date=reminder.payment_date,
        remind_days_before=reminder.remind_days_before,
        status=reminder.status,
        on_date=today,
        max_overdue_days=max_overdue_days,
    )

    result["reason"] = reason
    result["kind"] = kind

    if reason != REASON_DUE:
        return result

    if CHANNEL_EMAIL in channels:
        sent, skipped, error = _send_email_channel(
            reminder,
            today,
            dry_run,
        )

        result["results"][CHANNEL_EMAIL] = sent
        result["skipped"][CHANNEL_EMAIL] = skipped
        result["errors"][CHANNEL_EMAIL] = error

    if CHANNEL_PUSH in channels:
        sent, skipped, error = _send_push_channel(
            reminder,
            today,
            dry_run,
        )

        result["results"][CHANNEL_PUSH] = sent
        result["skipped"][CHANNEL_PUSH] = skipped
        result["errors"][CHANNEL_PUSH] = error

    result["sent"] = any(result["results"].values())

    return result


def _reminder_summary(reminder, result, today):
    return {
        "reminder_id": reminder.id,
        "name": reminder.name,
        "payment_date": reminder.payment_date.isoformat(),
        "kind": result.get("kind"),
        "days_until_due": calculate_days_until_due(
            reminder.payment_date,
            today,
        ),
        "days_overdue": calculate_days_overdue(
            reminder.payment_date,
            today,
        ),
        "email": result["results"][CHANNEL_EMAIL],
        "push": result["results"][CHANNEL_PUSH],
        "reason": result.get("reason"),
        "skipped": {
            key: value
            for key, value in result["skipped"].items()
            if value
        },
        "errors": {
            key: value
            for key, value in result["errors"].items()
            if value
        },
    }


def _channel_skip_reason(result):
    skipped = [
        value
        for value in result["skipped"].values()
        if value
    ]

    if skipped:
        return ", ".join(skipped)

    return REASON_CADENCE_SKIP


def run_due_reminders(
    *,
    user=None,
    notification_date=None,
    channels=None,
    dry_run=False,
    lookback_days=None,
    max_overdue_days=None,
    include_skipped=True,
):
    """Process every reminder that is due on the given date."""

    today = notification_date or timezone.localdate()

    if lookback_days is None:
        lookback_days = getattr(
            settings,
            "REMINDER_OVERDUE_LOOKBACK_DAYS",
            365,
        )

    if max_overdue_days is None:
        max_overdue_days = getattr(
            settings,
            "REMINDER_OVERDUE_MAX_DAYS",
            0,
        )

    queryset = FinancialReminder.objects.filter(
        status=FinancialReminder.Status.PENDING,
    )

    if user is not None:
        queryset = queryset.filter(user=user)

    if lookback_days:
        queryset = queryset.filter(
            payment_date__gte=(
                today - timedelta(days=lookback_days)
            ),
        )

    queryset = (
        queryset
        .filter(
            payment_date__lte=(
                today + timedelta(days=UPCOMING_LOOKAHEAD_DAYS)
            ),
        )
        .select_related("user")
        .order_by("payment_date", "id")
    )

    summary = {
        "date": today.isoformat(),
        "dry_run": dry_run,
        "checked": 0,
        "sent": [],
        "skipped": [],
        "errors": [],
    }

    for reminder in queryset.iterator(chunk_size=200):
        summary["checked"] += 1

        result = send_financial_reminder_notifications(
            reminder,
            notification_date=today,
            channels=channels,
            dry_run=dry_run,
            max_overdue_days=max_overdue_days,
        )

        item = _reminder_summary(reminder, result, today)

        if result["sent"]:
            summary["sent"].append(item)
        elif include_skipped:
            item["reason"] = (
                result["reason"]
                if result["reason"] != REASON_DUE
                else _channel_skip_reason(result)
            )
            summary["skipped"].append(item)

        if any(result["errors"].values()):
            summary["errors"].append(item)

    return summary


def send_todays_financial_reminders():
    """Backwards-compatible wrapper around :func:`run_due_reminders`."""

    return run_due_reminders()


__all__ = [
    "CHANNEL_EMAIL",
    "CHANNEL_PUSH",
    "KIND_OVERDUE",
    "REASON_CADENCE_SKIP",
    "REASON_DUE",
    "get_notification_message",
    "get_push_title",
    "run_due_reminders",
    "send_expo_push_notification",
    "send_financial_reminder_notifications",
    "send_todays_financial_reminders",
]
