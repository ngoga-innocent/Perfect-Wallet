"""Notification cadence and recurrence rules.

This module is deliberately free of I/O so the scheduling rules can be
unit tested without touching email, push notifications or the database.
"""

import calendar
from datetime import date, timedelta

from ..models import FinancialReminder


# Overdue reminders notify on the 1st, 3rd and 7th day past due and then
# every 7 days (14, 21, 28, ...).
OVERDUE_EXACT_DAYS = (1, 3, 7)
OVERDUE_WEEKLY_ANCHOR = 7

# Safety stop for monthly recurrence arithmetic.
MAX_RECURRENCE_STEPS = 1200

REASON_DUE = "due"
REASON_NOT_PENDING = "not_pending"
REASON_WINDOW_NOT_STARTED = "window_not_started"
REASON_CADENCE_SKIP = "cadence_skip"
REASON_OVERDUE_EXPIRED = "overdue_expired"

KIND_UPCOMING = "upcoming"
KIND_OVERDUE = "overdue"


def overdue_day_due(days_overdue):
    """Return True when an overdue item should notify today.

    Cadence: 1, 3, 7, then every 7 days (14, 21, 28, ...).
    """

    if days_overdue < 1:
        return False

    if days_overdue in OVERDUE_EXACT_DAYS:
        return True

    return (
        days_overdue > OVERDUE_WEEKLY_ANCHOR
        and (days_overdue - OVERDUE_WEEKLY_ANCHOR) % 7 == 0
    )


def notification_due_reason(
    *,
    payment_date,
    remind_days_before,
    status,
    on_date,
    max_overdue_days=0,
):
    """Return ``(reason, kind)`` for a reminder on a given date.

    ``reason`` is ``"due"`` when a notification should be sent.
    ``kind`` is ``"upcoming"`` or ``"overdue"`` and only set when due.
    """

    if status != FinancialReminder.Status.PENDING:
        return REASON_NOT_PENDING, None

    days_until = (payment_date - on_date).days

    if days_until >= 0:
        window_start = payment_date - timedelta(
            days=remind_days_before
        )

        if on_date < window_start:
            return REASON_WINDOW_NOT_STARTED, None

        # Items due today are "upcoming", not overdue.
        return REASON_DUE, KIND_UPCOMING

    days_late = -days_until

    if max_overdue_days and days_late > max_overdue_days:
        return REASON_OVERDUE_EXPIRED, None

    if overdue_day_due(days_late):
        return REASON_DUE, KIND_OVERDUE

    return REASON_CADENCE_SKIP, None


def notification_kind(payment_date, on_date):
    return (
        KIND_OVERDUE
        if payment_date < on_date
        else KIND_UPCOMING
    )


def days_overdue(payment_date, on_date):
    return max(0, (on_date - payment_date).days)


def days_until_due(payment_date, on_date):
    return (payment_date - on_date).days


def _add_months(anchor, months):
    """Add months, clamping the day to the end of the target month.

    The calculation always starts from the original ``anchor`` date so a
    reminder on the 31st keeps its intent: Jan 31 -> Feb 28 -> Mar 31.
    """

    total = anchor.month - 1 + months
    year = anchor.year + total // 12
    month = total % 12 + 1
    day = min(
        anchor.day,
        calendar.monthrange(year, month)[1],
    )
    return date(year, month, day)


def next_occurrence_date(due_date, recurrence, after):
    """Return the first occurrence strictly after ``after``.

    Returns ``None`` for non-recurring reminders.
    """

    if recurrence == FinancialReminder.Recurrence.NONE:
        return None

    if recurrence in (
        FinancialReminder.Recurrence.DAILY,
        FinancialReminder.Recurrence.WEEKLY,
    ):
        step_days = (
            1
            if recurrence == FinancialReminder.Recurrence.DAILY
            else 7
        )

        periods = ((after - due_date).days // step_days) + 1
        periods = max(periods, 1)

        return due_date + timedelta(days=periods * step_days)

    if recurrence == FinancialReminder.Recurrence.MONTHLY:
        months = 1

        while months <= MAX_RECURRENCE_STEPS:
            candidate = _add_months(due_date, months)

            if candidate > after:
                return candidate

            months += 1

        return None

    return None
