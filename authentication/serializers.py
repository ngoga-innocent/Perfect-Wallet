from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    password_confirmation = serializers.CharField(write_only=True)

    class Meta:
        model = User

        fields = [
            "id",
            "email",
            "phone_number",
            "password",
            "first_name",
            "last_name",
            "password_confirmation",
        ]

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirmation"]:
            raise serializers.ValidationError({"password": "Passwords do not match"})

        try:
            validate_password(attrs["password"])
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages})

        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirmation")

        return User.objects.create_user(
            email=validated_data["email"],
            phone_number=validated_data.get("phone_number"),
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            password=validated_data["password"],
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()

    password = serializers.CharField(write_only=True)

    def validate(self, attrs):

        user = authenticate(email=attrs["email"], password=attrs["password"])

        if not user:
            raise serializers.ValidationError("Invalid credentials")

        if not user.is_active:
            raise serializers.ValidationError("Account disabled")

        refresh = RefreshToken.for_user(user)

        return {
            "user": user,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "is_active",
        ]
        read_only_fields = [
            "id",
            "email",
        ]


class SetupPinSerializer(serializers.Serializer):
    pin = serializers.CharField(min_length=4, max_length=6, write_only=True)

    confirm_pin = serializers.CharField(write_only=True)

    def validate(self, attrs):

        if attrs["pin"] != attrs["confirm_pin"]:
            raise serializers.ValidationError(
                {"pin": "PIN confirmation does not match."}
            )

        return attrs


class VerifyPinSerializer(serializers.Serializer):
    pin = serializers.CharField(write_only=True)


class VerifyAuthenticatorSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=6, max_length=6)


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class VerifyPasswordResetOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()

    otp = serializers.CharField(
        min_length=6,
        max_length=6,
    )


class VerifyPinResetOTPSerializer(serializers.Serializer):
    otp = serializers.RegexField(
        regex=r"^\d{6}$",
        error_messages={
            "invalid": "OTP must be a 6-digit code.",
        },
    )


class ResetPinSerializer(serializers.Serializer):
    reset_token = serializers.CharField()
    pin = serializers.RegexField(
        regex=r"^\d{6}$",
        write_only=True,
        error_messages={
            "invalid": "PIN must contain exactly 6 digits.",
        },
    )
    confirm_pin = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs["pin"] != attrs["confirm_pin"]:
            raise serializers.ValidationError(
                {"confirm_pin": "PINs do not match."}
            )
        return attrs


class ResetPasswordSerializer(serializers.Serializer):
    reset_token = serializers.CharField()

    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
    )

    confirm_password = serializers.CharField(
        write_only=True,
        min_length=8,
    )

    def validate(self, attrs):

        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )

        return attrs


# REFRESH TOKEN
# from rest_framework_simplejwt.serializers import TokenRefreshSerializer


class WalletFlowTokenRefreshSerializer(TokenRefreshSerializer):
    """
    Handles refresh token validation and returns
    a new access token.
    """

    def validate(self, attrs):
        data = super().validate(attrs)

        return {
            "access": data["access"],
            **({"refresh": data["refresh"]} if "refresh" in data else {}),
        }


from rest_framework_simplejwt.serializers import TokenVerifySerializer


class WalletFlowTokenVerifySerializer(TokenVerifySerializer):
    pass
    from rest_framework import serializers

    from .models import User


class CurrentUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "is_active",
            "is_verified",
        ]
        read_only_fields = ["id", "email", "is_active", "is_verified"]
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

User = get_user_model()


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=False,
    )

    new_password = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=False,
    )

    confirm_password = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=False,
    )

    def validate(self, attrs):
        user = self.context["request"].user

        current_password = attrs["current_password"]
        new_password = attrs["new_password"]
        confirm_password = attrs["confirm_password"]

        # -----------------------------------------
        # Verify current password
        # -----------------------------------------

        if not user.check_password(current_password):
            raise serializers.ValidationError(
                {
                    "current_password": "Current password is incorrect."
                }
            )

        # -----------------------------------------
        # Confirm new password
        # -----------------------------------------

        if new_password != confirm_password:
            raise serializers.ValidationError(
                {
                    "confirm_password": "New passwords do not match."
                }
            )

        # -----------------------------------------
        # Prevent reusing current password
        # -----------------------------------------

        if user.check_password(new_password):
            raise serializers.ValidationError(
                {
                    "new_password": (
                        "New password must be different from your current password."
                    )
                }
            )

        # -----------------------------------------
        # Django password validation
        # -----------------------------------------

        try:
            validate_password(
                new_password,
                user=user,
            )
        except serializers.ValidationError:
            raise
        except Exception as error:
            raise serializers.ValidationError(
                {
                    "new_password": error.messages
                }
            )

        return attrs
# core/serializers.py

from rest_framework import serializers
from .models import AppVersion


class AppVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AppVersion
        fields = [
            "id",
            "platform",
            "latest_version",
            "minimum_version",
            "update_url",
            "force_update",
            "is_active",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "updated_at",
        ]


class DeleteAccountSerializer(serializers.Serializer):
    """Confirms a destructive account deletion request.

    The caller must re-enter the account password and type the literal
    string ``DELETE``. Both checks are enforced server-side so a client
    bug or a stale token cannot delete an account by accident.
    """

    password = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=False,
    )

    confirmation = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=False,
    )

    def validate_confirmation(self, value):
        if value != "DELETE":
            raise serializers.ValidationError(
                'Type "DELETE" to confirm account deletion.'
            )
        return value

    def validate(self, attrs):
        user = self.context["request"].user

        if not user.check_password(attrs["password"]):
            raise serializers.ValidationError(
                {"password": "Password is incorrect."}
            )

        return attrs