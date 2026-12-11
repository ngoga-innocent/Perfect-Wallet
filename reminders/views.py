import secrets
from decimal import Decimal

from django.conf import settings
from django.db import transaction as db_transaction
from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from .models import FinancialReminder, UserDevice
from .serializers import (
    FinancialReminderSerializer,
    UserDeviceSerializer,
)
from .services.cadence import next_occurrence_date
from .services.notification import (
    CHANNEL_EMAIL,
    run_due_reminders,
)


class FinancialReminderViewSet(ModelViewSet):

    serializer_class = FinancialReminderSerializer
    permission_classes = [IsAuthenticated]
    # Declared so action-level ``throttle_scope`` is accepted by DRF.
    throttle_scope = None

    def get_queryset(self):
        return (
            FinancialReminder.objects
            .filter(user=self.request.user)
            .order_by("payment_date", "-created_at")
        )

    def perform_create(self, serializer):
        serializer.save(
            user=self.request.user
        )

    def perform_update(self, serializer):
        serializer.save()

    def _next_occurrence(self, reminder):
        if reminder.status != FinancialReminder.Status.COMPLETED:
            return None

        return (
            reminder.generated_next
            .filter(status=FinancialReminder.Status.PENDING)
            .first()
        )

    def _success(self, message, reminder, next_occurrence=None):
        return Response(
            {
                "success": True,
                "message": message,
                "data": self.get_serializer(reminder).data,
                "next_occurrence": (
                    self.get_serializer(next_occurrence).data
                    if next_occurrence
                    else None
                ),
            },
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="complete",
    )
    @db_transaction.atomic
    def complete(self, request, *args, **kwargs):

        reminder = self.get_object()

        if reminder.status == (
            FinancialReminder.Status.COMPLETED
        ):
            return self._success(
                "This reminder has already been completed.",
                reminder,
                self._next_occurrence(reminder),
            )

        reminder.status = (
            FinancialReminder.Status.COMPLETED
        )

        reminder.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        next_reminder = None

        next_date = next_occurrence_date(
            reminder.payment_date,
            reminder.recurrence,
            timezone.localdate(),
        )

        if next_date:

            # The unique ``generated_from`` constraint makes this
            # retry-safe: a repeated completion reuses the existing
            # next occurrence instead of creating a duplicate.
            next_reminder, _created = (
                FinancialReminder.objects.get_or_create(
                    generated_from=reminder,
                    defaults={
                        "user": reminder.user,
                        "name": reminder.name,
                        "amount": reminder.amount,
                        "payment_date": next_date,
                        "remind_days_before": (
                            reminder.remind_days_before
                        ),
                        "recurrence": reminder.recurrence,
                        "status": (
                            FinancialReminder.Status.PENDING
                        ),
                    },
                )
            )

        return self._success(
            "Reminder marked as completed.",
            reminder,
            next_reminder,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="reopen",
    )
    @db_transaction.atomic
    def reopen(self, request, *args, **kwargs):

        reminder = self.get_object()

        if reminder.status == (
            FinancialReminder.Status.PENDING
        ):
            return self._success(
                "This reminder is already pending.",
                reminder,
            )

        # Remove the automatically generated next occurrence (if it is
        # still pending) so the series does not contain two open items.
        generated = (
            reminder.generated_next
            .filter(status=FinancialReminder.Status.PENDING)
            .first()
        )

        if generated:
            generated.delete()

        reminder.status = (
            FinancialReminder.Status.PENDING
        )

        reminder.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        return self._success(
            "Reminder reopened.",
            reminder,
        )

    @action(
        detail=False,
        methods=["post"],
        url_path="sync",
        throttle_classes=[ScopedRateThrottle],
        throttle_scope="reminder_sync",
    )
    def sync(self, request):

        today = timezone.localdate()

        summary = run_due_reminders(
            user=request.user,
            channels=(CHANNEL_EMAIL,),
        )

        overdue = (
            FinancialReminder.objects
            .filter(
                user=request.user,
                status=FinancialReminder.Status.PENDING,
                payment_date__lt=today,
            )
            .aggregate(
                count=Count("id"),
                total=Sum("amount"),
            )
        )

        total = overdue["total"] or Decimal("0.00")

        return Response(
            {
                "success": True,
                "server_today": today.isoformat(),
                "data": {
                    "overdue": {
                        "count": overdue["count"] or 0,
                        "total": f"{total:.2f}",
                    },
                    "processed": {
                        "checked": summary["checked"],
                        "sent": len(summary["sent"]),
                        "skipped": len(summary["skipped"]),
                        "errors": len(summary["errors"]),
                    },
                },
            },
            status=status.HTTP_200_OK,
        )


class RegisterDeviceView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = UserDeviceSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Invalid device information.",
                    "data": None,
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        expo_push_token = serializer.validated_data["expo_push_token"]
        platform = serializer.validated_data.get("platform", "unknown")
        device_name = serializer.validated_data.get("device_name")

        device, created = UserDevice.objects.update_or_create(
            expo_push_token=expo_push_token,
            defaults={
                "user": request.user,
                "platform": platform,
                "device_name": device_name,
                "is_active": True,
                "last_registered_at": timezone.now(),
            },
        )

        return Response(
            {
                "success": True,
                "message": (
                    "Device registered successfully."
                    if created
                    else "Device registration updated successfully."
                ),
                "data": UserDeviceSerializer(device).data,
                "errors": None,
            },
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
        )


class RunRemindersTaskView(APIView):
    """Secret-token HTTP trigger for hosts that cannot run ``manage.py``.

    The primary scheduler is the ``send_financial_reminder`` management
    command run from cron. This endpoint exists as a fallback and must be
    called with a valid ``X-Task-Token`` header.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reminder_task"

    def post(self, request):
        expected = getattr(
            settings,
            "REMINDER_TASK_TOKEN",
            "",
        )

        provided = request.headers.get(
            "X-Task-Token",
            "",
        )

        if (
            not expected
            or not secrets.compare_digest(provided, expected)
        ):
            return Response(
                {
                    "success": False,
                    "message": (
                        "Invalid or missing task token."
                    ),
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        raw_date = (
            request.data.get("date")
            or request.query_params.get("date")
        )

        notification_date = None

        if raw_date:
            notification_date = parse_date(raw_date)

            if notification_date is None:
                raise ValidationError(
                    {
                        "date": (
                            "Invalid date. Use YYYY-MM-DD."
                        )
                    }
                )

        raw_dry_run = (
            request.data.get("dry_run")
            or request.query_params.get("dry_run")
        )

        dry_run = str(raw_dry_run).lower() in (
            "1",
            "true",
            "yes",
        )

        summary = run_due_reminders(
            notification_date=notification_date,
            dry_run=dry_run,
        )

        return Response(
            {
                "success": True,
                "data": summary,
            },
            status=status.HTTP_200_OK,
        )
