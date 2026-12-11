from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core.cache import cache
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from common.otp import OTPService

from .models import AppVersion

User = get_user_model()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AuthenticationFlowTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="user@example.com",
            password="OldPass!234",
            first_name="Test",
            last_name="User",
        )

    def test_registration_saves_names_and_validates_password(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "email": "new@example.com",
                "first_name": "New",
                "last_name": "Person",
                "phone_number": "+250700000000",
                "password": "StrongPass!234",
                "password_confirmation": "StrongPass!234",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.first_name, "New")
        self.assertEqual(user.last_name, "Person")

    def test_login_is_rate_limited(self):
        for _ in range(5):
            response = self.client.post(
                "/api/auth/login/",
                {"email": self.user.email, "password": "wrong-password"},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        response = self.client.post(
            "/api/auth/login/",
            {"email": self.user.email, "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @patch("authentication.views.EmailService.send_pin_changed")
    def test_pin_reset_flow_updates_existing_security_fields(self, _send_email):
        self.client.force_authenticate(self.user)
        _, otp = OTPService.create(user=self.user, purpose="pin_reset")

        verify_response = self.client.post(
            "/api/auth/security/pin_reset/verify_otp/",
            {"otp": otp},
            format="json",
        )
        self.assertEqual(verify_response.status_code, status.HTTP_200_OK)
        reset_token = verify_response.data["data"]["reset_token"]

        reset_response = self.client.post(
            "/api/auth/security/pin_reset/reset_pin/",
            {
                "reset_token": reset_token,
                "pin": "123456",
                "confirm_pin": "123456",
            },
            format="json",
        )

        self.assertEqual(reset_response.status_code, status.HTTP_200_OK)
        self.user.security.refresh_from_db()
        self.assertTrue(check_password("123456", self.user.security.pin_hash))

    @patch("authentication.views.EmailService.send_password_changed")
    def test_change_password_endpoint_updates_password(self, _send_email):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/auth/change-password/",
            {
                "current_password": "OldPass!234",
                "new_password": "NewPass!234",
                "confirm_password": "NewPass!234",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewPass!234"))

    def test_delete_account_requires_literal_confirmation(self):
        self.client.force_authenticate(self.user)
        response = self.client.delete(
            "/api/auth/me/",
            {
                "password": "OldPass!234",
                "confirmation": "delete",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_delete_account_rejects_wrong_password(self):
        self.client.force_authenticate(self.user)
        response = self.client.delete(
            "/api/auth/me/",
            {
                "password": "WrongPass!234",
                "confirmation": "DELETE",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_delete_account_removes_user_after_confirmation(self):
        self.client.force_authenticate(self.user)
        response = self.client.delete(
            "/api/auth/me/",
            {
                "password": "OldPass!234",
                "confirmation": "DELETE",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())


class AppVersionTests(APITestCase):
    def test_current_returns_active_version_for_platform(self):
        AppVersion.objects.create(
            platform="android",
            latest_version="1.2.0",
            minimum_version="1.0.0",
            update_url="https://example.com/update",
        )

        response = self.client.get(
            "/api/auth/app-versions/current/",
            {"platform": "android"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["latest_version"], "1.2.0")
        self.assertEqual(response.data["minimum_version"], "1.0.0")

    def test_current_requires_a_valid_platform(self):
        response = self.client.get("/api/auth/app-versions/current/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
