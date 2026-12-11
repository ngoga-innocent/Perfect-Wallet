from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_date

from reminders.services.notification import (
    CHANNEL_EMAIL,
    CHANNEL_PUSH,
    run_due_reminders,
)


def _resolve_user(value):
    User = get_user_model()

    if value.isdigit():
        return User.objects.filter(pk=int(value)).first()

    return User.objects.filter(email__iexact=value).first()


class Command(BaseCommand):

    help = (
        "Send financial reminder email and push notifications "
        "that are due on a given date."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            help=(
                "Process reminders for this date (YYYY-MM-DD). "
                "Defaults to today."
            ),
        )

        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be sent without sending anything.",
        )

        parser.add_argument(
            "--user",
            help="Only process reminders for this user ID or email.",
        )

        parser.add_argument(
            "--email-only",
            action="store_true",
            help="Only send email notifications.",
        )

        parser.add_argument(
            "--push-only",
            action="store_true",
            help="Only send push notifications.",
        )

        parser.add_argument(
            "--lookback-days",
            type=int,
            help=(
                "How many days back to look for overdue reminders. "
                "0 means no limit."
            ),
        )

        parser.add_argument(
            "--max-overdue-days",
            type=int,
            help=(
                "Stop notifying after this many days overdue. "
                "0 means no limit."
            ),
        )

        parser.add_argument(
            "--fail-on-error",
            action="store_true",
            help="Exit with an error when any notification fails.",
        )

    def handle(self, *args, **options):
        if options["email_only"] and options["push_only"]:
            raise CommandError(
                "--email-only and --push-only cannot be used together."
            )

        if options["email_only"]:
            channels = (CHANNEL_EMAIL,)
        elif options["push_only"]:
            channels = (CHANNEL_PUSH,)
        else:
            channels = (CHANNEL_EMAIL, CHANNEL_PUSH)

        notification_date = None

        if options["date"]:
            notification_date = parse_date(options["date"])

            if notification_date is None:
                raise CommandError(
                    "Invalid --date value. Use YYYY-MM-DD."
                )

        user = None

        if options["user"]:
            user = _resolve_user(options["user"])

            if user is None:
                raise CommandError(
                    f"User not found: {options['user']}"
                )

        if options["dry_run"]:
            self.stdout.write(
                self.style.WARNING(
                    "Dry run: no notifications will be sent."
                )
            )

        summary = run_due_reminders(
            user=user,
            notification_date=notification_date,
            channels=channels,
            dry_run=options["dry_run"],
            lookback_days=options["lookback_days"],
            max_overdue_days=options["max_overdue_days"],
        )

        self.stdout.write(
            f"{summary['date']}: "
            f"checked={summary['checked']} "
            f"sent={len(summary['sent'])} "
            f"skipped={len(summary['skipped'])} "
            f"errors={len(summary['errors'])}"
        )

        for item in summary["sent"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"  sent     {self._format_item(item)}"
                )
            )

        for item in summary["skipped"]:
            self.stdout.write(
                f"  skipped  {self._format_item(item)}"
            )

        for item in summary["errors"]:
            self.stdout.write(
                self.style.ERROR(
                    f"  error    {self._format_item(item)}"
                )
            )

        if options["fail_on_error"] and summary["errors"]:
            raise CommandError(
                f"{len(summary['errors'])} reminder(s) failed."
            )

    def _format_item(self, item):
        if item["kind"] == "overdue":
            when = f"overdue {item['days_overdue']}d"
        elif item["days_until_due"] == 0:
            when = "due today"
        else:
            when = f"due in {item['days_until_due']}d"

        channels = []

        for key in ("email", "push"):
            if item[key]:
                channels.append(f"{key}=ok")
            elif item["errors"].get(key):
                channels.append(f"{key}=error")
            elif item["skipped"].get(key):
                channels.append(f"{key}={item['skipped'][key]}")
            else:
                channels.append(f"{key}=-")

        reason = item.get("reason")

        if reason and reason not in (
            "due",
            "upcoming",
            "overdue",
        ):
            channels.append(f"({reason})")

        return (
            f"#{item['reminder_id']:<6} "
            f"{item['name'][:28]:<28} "
            f"[{when}] "
            + " ".join(channels)
        )
