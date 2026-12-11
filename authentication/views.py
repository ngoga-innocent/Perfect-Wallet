import logging

import pyotp
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.shortcuts import render
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

from common.email import EmailService
from common.otp import OTPService
from common.reset_tokens import (
    create_password_reset_token,
    verify_password_reset_token,
)
from common.responses import ApiResponse

from .models import AppVersion, UserSecurity
from .serializers import (
    AppVersionSerializer,
    ChangePasswordSerializer,
    DeleteAccountSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    ResetPinSerializer,
    SetupPinSerializer,
    UserSerializer,
    VerifyAuthenticatorSerializer,
    VerifyPasswordResetOTPSerializer,
    VerifyPinResetOTPSerializer,
    VerifyPinSerializer,
    WalletFlowTokenRefreshSerializer,
    WalletFlowTokenVerifySerializer,
)
from .utils import generate_qr_code, generate_totp_secret

logger = logging.getLogger(__name__)
User = get_user_model()


def home(request):
    return render(request, "index.html")


class WalletFlowTokenVerifyView(TokenVerifyView):
    serializer_class = WalletFlowTokenVerifySerializer


class WalletFlowTokenRefreshView(TokenRefreshView):
    serializer_class = WalletFlowTokenRefreshSerializer


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "registration"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return ApiResponse.success(
            message="Account created successfully.",
            data={"user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class UserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return ApiResponse.success(
            message="Profile retrieved successfully.",
            data=serializer.data,
        )

    def patch(self, request):
        serializer = UserSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return ApiResponse.success(
            message="Profile updated successfully.",
            data=UserSerializer(user).data,
        )

    def put(self, request):
        serializer = UserSerializer(request.user, data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return ApiResponse.success(
            message="Profile updated successfully.",
            data=UserSerializer(user).data,
        )

    def delete(self, request):
        serializer = DeleteAccountSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        try:
            request.user.delete()
            return ApiResponse.success(message="Account deleted successfully.")
        except Exception:
            logger.exception("Unable to delete user account.")
            return ApiResponse.error(
                message="Unable to delete your account.",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = data["user"]

        try:
            security = user.security
        except UserSecurity.DoesNotExist:
            security = None

        methods = []
        if security:
            if security.pin_hash:
                methods.append("pin")
            if security.authenticator_enabled:
                methods.append("authenticator")

        security_setup_required = len(methods) == 0

        return ApiResponse.success(
            message="Login successful.",
            data={
                "access": data["access"],
                "refresh": data["refresh"],
                "user": UserSerializer(user).data,
                "security": {
                    "setup_required": security_setup_required,
                    "verification_required": not security_setup_required,
                    "methods": methods,
                },
            },
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return ApiResponse.error(
                message="Refresh token is required.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            RefreshToken(refresh_token).blacklist()
            return ApiResponse.success(message="Logged out successfully.")
        except TokenError:
            return ApiResponse.error(
                message="Invalid or expired token.",
                status=status.HTTP_400_BAD_REQUEST,
            )


class SetupPinView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SetupPinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pin = serializer.validated_data["pin"]

        security, _ = UserSecurity.objects.get_or_create(user=request.user)
        if security.pin_hash:
            return ApiResponse.error(
                message="PIN is already configured.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        security.pin_hash = make_password(pin)
        security.save(update_fields=["pin_hash", "updated_at"])
        return ApiResponse.success(message="PIN setup completed successfully.")


class VerifyPinView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "security_verification"

    def post(self, request):
        serializer = VerifyPinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            security = request.user.security
        except UserSecurity.DoesNotExist:
            return ApiResponse.error(
                message="Security profile not found.",
                status=status.HTTP_404_NOT_FOUND,
            )

        if not security.pin_hash:
            return ApiResponse.error(
                message="PIN is not enabled.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not check_password(serializer.validated_data["pin"], security.pin_hash):
            return ApiResponse.error(
                message="Invalid PIN.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        return ApiResponse.success(message="PIN verified.")


class SetupAuthenticatorView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        security, _ = UserSecurity.objects.get_or_create(user=request.user)
        secret = generate_totp_secret()
        security.totp_secret = secret
        security.authenticator_enabled = False
        security.save(
            update_fields=[
                "totp_secret",
                "authenticator_enabled",
                "updated_at",
            ]
        )

        qr = generate_qr_code(secret, request.user.email)
        return ApiResponse.success(
            message="Authenticator setup initiated.",
            data={
                "secret": secret,
                "otpauth_url": qr["uri"],
                "qr_code": qr["qr_code"],
            },
        )


class VerifyAuthenticatorView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "security_verification"

    def post(self, request):
        serializer = VerifyAuthenticatorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        security, _ = UserSecurity.objects.get_or_create(user=request.user)

        if not security.totp_secret:
            return ApiResponse.error(
                message="Authenticator setup not started.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        totp = pyotp.TOTP(security.totp_secret)
        if not totp.verify(serializer.validated_data["code"]):
            return ApiResponse.error(
                message="Invalid authenticator code.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        security.authenticator_enabled = True
        security.save(update_fields=["authenticator_enabled", "updated_at"])
        return ApiResponse.success(message="Authenticator enabled successfully.")


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = User.objects.filter(email__iexact=email).first()

        if not user:
            return ApiResponse.success(
                message=(
                    "If an account exists for this email, "
                    "a verification code has been sent."
                )
            )

        otp_record, otp = OTPService.create(
            user=user,
            purpose="password_reset",
        )

        try:
            EmailService.send_otp(
                user=user,
                otp=otp,
                purpose="password_reset",
            )
        except Exception:
            otp_record.verified = True
            otp_record.save(update_fields=["verified"])
            logger.exception("Unable to send password reset email.")
            return ApiResponse.error(
                message=(
                    "We could not send the verification email. "
                    "Please try again later."
                ),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return ApiResponse.success(
            message=(
                "If an account exists for this email, "
                "a verification code has been sent."
            )
        )


class VerifyPasswordResetOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "otp"

    def post(self, request):
        serializer = VerifyPasswordResetOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        otp = serializer.validated_data["otp"]
        user = User.objects.filter(email__iexact=email).first()

        if not user:
            return ApiResponse.error(
                message="Invalid OTP.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        verified, error = OTPService.verify(
            user=user,
            purpose="password_reset",
            otp=otp,
        )
        if not verified:
            return ApiResponse.error(
                message=error or "Invalid OTP.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        otp_record = (
            user.otp_verifications.filter(
                purpose="password_reset",
                verified=True,
            )
            .order_by("-updated_at")
            .first()
        )
        if not otp_record:
            return ApiResponse.error(
                message="OTP verification could not be completed.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        reset_token = create_password_reset_token(
            user=user,
            otp_id=otp_record.id,
            purpose="password_reset",
        )
        return ApiResponse.success(
            message="OTP verified successfully.",
            data={"reset_token": reset_token, "expires_in": 600},
        )


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_token = serializer.validated_data["reset_token"]
        new_password = serializer.validated_data["new_password"]

        try:
            payload = verify_password_reset_token(reset_token)
        except signing.SignatureExpired:
            return ApiResponse.error(
                message="Password reset session has expired.",
                status=status.HTTP_400_BAD_REQUEST,
            )
        except signing.BadSignature:
            return ApiResponse.error(
                message="Invalid password reset token.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        if payload.get("purpose") != "password_reset":
            return ApiResponse.error(
                message="Invalid password reset token.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(id=payload.get("user_id")).first()
        if not user:
            return ApiResponse.error(
                message="Invalid password reset request.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_password(new_password, user=user)
        except Exception as password_error:
            return ApiResponse.error(
                message="Password is not valid.",
                errors={"new_password": password_error.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.save(update_fields=["password"])

        try:
            EmailService.send_password_changed(user=user)
        except Exception:
            logger.exception("Unable to send password changed notification.")

        return ApiResponse.success(message="Password reset successfully.")


class ForgotPinView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "pin_reset"

    def post(self, request):
        otp_record, otp = OTPService.create(
            user=request.user,
            purpose="pin_reset",
        )

        try:
            EmailService.send_otp(
                user=request.user,
                otp=otp,
                purpose="pin_reset",
            )
        except Exception:
            otp_record.verified = True
            otp_record.save(update_fields=["verified"])
            logger.exception("Unable to send PIN reset email.")
            return ApiResponse.error(
                message=(
                    "We could not send the verification code. "
                    "Please try again later."
                ),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return ApiResponse.success(
            message="A verification code has been sent to your registered email."
        )


class VerifyPinResetOTPView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "otp"

    def post(self, request):
        serializer = VerifyPinResetOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        verified, error, otp_record = OTPService.verify_with_record(
            user=request.user,
            purpose="pin_reset",
            otp=serializer.validated_data["otp"],
        )
        if not verified or not otp_record:
            return ApiResponse.error(
                message=error or "Invalid OTP.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        reset_token = create_password_reset_token(
            user=request.user,
            otp_id=otp_record.id,
            purpose="pin_reset",
        )
        return ApiResponse.success(
            message="OTP verified successfully.",
            data={"reset_token": reset_token, "expires_in": 600},
        )


class ResetPinView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "pin_reset"

    def post(self, request):
        serializer = ResetPinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_token = serializer.validated_data["reset_token"]

        try:
            payload = verify_password_reset_token(reset_token)
        except signing.SignatureExpired:
            return ApiResponse.error(
                message="PIN reset session has expired.",
                status=status.HTTP_400_BAD_REQUEST,
            )
        except signing.BadSignature:
            return ApiResponse.error(
                message="Invalid PIN reset token.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        if payload.get("purpose") != "pin_reset":
            return ApiResponse.error(
                message="Invalid PIN reset token.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        if str(payload.get("user_id")) != str(request.user.id):
            return ApiResponse.error(
                message="Invalid PIN reset request.",
                status=status.HTTP_403_FORBIDDEN,
            )

        security, _ = UserSecurity.objects.get_or_create(user=request.user)
        security.pin_hash = make_password(serializer.validated_data["pin"])
        security.save(update_fields=["pin_hash", "updated_at"])

        try:
            EmailService.send_pin_changed(user=request.user)
        except Exception:
            logger.exception("Unable to send PIN changed notification.")

        return ApiResponse.success(message="Wallet PIN reset successfully.")


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "password_change"

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])

        try:
            EmailService.send_password_changed(user=user)
        except Exception:
            logger.exception("Unable to send password changed notification.")

        return ApiResponse.success(message="Password changed successfully.")


class AppVersionViewSet(viewsets.ModelViewSet):
    queryset = AppVersion.objects.all().order_by("-updated_at")
    serializer_class = AppVersionSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve", "current"]:
            return [AllowAny()]
        return [IsAdminUser()]

    def get_queryset(self):
        queryset = AppVersion.objects.all()
        platform = self.request.query_params.get("platform")
        if platform:
            queryset = queryset.filter(platform=platform, is_active=True)
        return queryset.order_by("-updated_at")

    @action(detail=False, methods=["get"])
    def current(self, request):
        platform = request.query_params.get("platform")
        if platform not in {"android", "ios"}:
            return ApiResponse.error(
                message="A valid platform (android or ios) is required.",
                status=status.HTTP_400_BAD_REQUEST,
            )

        app_version = (
            AppVersion.objects.filter(platform=platform, is_active=True)
            .order_by("-updated_at")
            .first()
        )
        if not app_version:
            return ApiResponse.error(
                message="No active app version was found for this platform.",
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(self.get_serializer(app_version).data)
