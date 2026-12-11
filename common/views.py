"""Public-facing views shared across the project.

The API homepage (`/api/`) gives people who hit the bare API host an
overview of the platform instead of a 404: the modules, the endpoint
directory, the auth model and how to get started. It uses the same
design tokens as the marketing site (`templates/index.html`) and the
transactional emails so the product feels consistent end to end.
"""

from django.shortcuts import render


# ---------------------------------------------------------------------
# Icons (inner SVG markup, rendered inside a 24x24 stroked <svg>)
# ---------------------------------------------------------------------

_ICON_SHIELD = (
    '<path d="M12 3 5 6v5c0 4.4 2.9 7.6 7 9 4.1-1.4 7-4.6 7-9V6l-7-3Z"/>'
    '<path d="m9 12 2 2 4-4"/>'
)
_ICON_WALLET = (
    '<rect x="3" y="6" width="18" height="13" rx="2"/>'
    '<path d="M3 10h18"/>'
    '<circle cx="16.5" cy="14" r="1.2"/>'
)
_ICON_TRANSACTIONS = (
    '<path d="M7 4v16"/>'
    '<path d="m4 7 3-3 3 3"/>'
    '<path d="M17 20V4"/>'
    '<path d="m20 17-3 3-3-3"/>'
)
_ICON_TAG = (
    '<path d="M3 7a2 2 0 0 1 2-2h5l9 9a2 2 0 0 1 0 2.8l-4.2 4.2'
    'a2 2 0 0 1-2.8 0L3 12V7Z"/>'
    '<circle cx="7.5" cy="7.5" r="1.2"/>'
)
_ICON_BRIEFCASE = (
    '<rect x="3" y="7" width="18" height="13" rx="2"/>'
    '<path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
    '<path d="M3 12h18"/>'
)
_ICON_BANKNOTE = (
    '<rect x="2" y="6" width="20" height="12" rx="2"/>'
    '<circle cx="12" cy="12" r="2.5"/>'
    '<path d="M6 12h.01M18 12h.01"/>'
)
_ICON_CALENDAR = (
    '<rect x="3" y="4" width="18" height="17" rx="2"/>'
    '<path d="M8 2v4M16 2v4M3 10h18"/>'
    '<path d="M12 13.5V16l2 1.2"/>'
)
_ICON_DASHBOARD = (
    '<rect x="3" y="3" width="7" height="9" rx="1.5"/>'
    '<rect x="14" y="3" width="7" height="5" rx="1.5"/>'
    '<rect x="14" y="12" width="7" height="9" rx="1.5"/>'
    '<rect x="3" y="16" width="7" height="5" rx="1.5"/>'
)


# ---------------------------------------------------------------------
# Module overview cards
# ---------------------------------------------------------------------

MODULES = [
    {
        "name": "Authentication & Security",
        "path": "/api/auth/",
        "tone": "primary",
        "icon": _ICON_SHIELD,
        "description": (
            "JWT sessions, transaction PINs, TOTP authenticators and "
            "OTP-based password and PIN recovery."
        ),
    },
    {
        "name": "Accounts",
        "path": "/api/accounts/",
        "tone": "emerald",
        "icon": _ICON_WALLET,
        "description": (
            "Bank, mobile money, savings and cash accounts with live "
            "balances kept in sync by every transaction."
        ),
    },
    {
        "name": "Transactions",
        "path": "/api/transactions/",
        "tone": "gold",
        "icon": _ICON_TRANSACTIONS,
        "description": (
            "Income, expenses and transfers, with balance effects, "
            "period stats and per-account history."
        ),
    },
    {
        "name": "Categories",
        "path": "/api/categories/",
        "tone": "blue",
        "icon": _ICON_TAG,
        "description": (
            "Reusable income and expense categories that keep reporting "
            "and budgets organised."
        ),
    },
    {
        "name": "Businesses",
        "path": "/api/businesses/",
        "tone": "emerald",
        "icon": _ICON_BRIEFCASE,
        "description": (
            "Business profiles with transactions and performance "
            "reporting. Deactivated, never deleted, so history survives."
        ),
    },
    {
        "name": "Loans",
        "path": "/api/loans/",
        "tone": "gold",
        "icon": _ICON_BANKNOTE,
        "description": (
            "Money lent or borrowed, repayment tracking and outstanding "
            "balances in one place."
        ),
    },
    {
        "name": "Financial Reminders",
        "path": "/api/financial-reminders/",
        "tone": "primary",
        "icon": _ICON_CALENDAR,
        "description": (
            "Due and overdue reminders with recurring occurrences and "
            "in-app, push and email delivery."
        ),
    },
    {
        "name": "Dashboard",
        "path": "/api/dashboard/",
        "tone": "blue",
        "icon": _ICON_DASHBOARD,
        "description": (
            "One aggregated view: balance, monthly income and expenses, "
            "loans, upcoming events and recent activity."
        ),
    },
]


# ---------------------------------------------------------------------
# Endpoint directory
# ---------------------------------------------------------------------

ENDPOINT_GROUPS = [
    {
        "name": "Authentication & Security",
        "base": "/api/auth/",
        "items": [
            {
                "method": "POST",
                "path": "/api/auth/register/",
                "description": "Create a new account.",
            },
            {
                "method": "POST",
                "path": "/api/auth/login/",
                "description": "Obtain access and refresh tokens.",
            },
            {
                "method": "POST",
                "path": "/api/auth/token/refresh/",
                "description": "Exchange a refresh token for a new access token.",
            },
            {
                "method": "POST",
                "path": "/api/auth/token/verify/",
                "description": "Validate an access token.",
            },
            {
                "method": "POST",
                "path": "/api/auth/logout/",
                "description": "Blacklist the active refresh token.",
            },
            {
                "method": "GET",
                "path": "/api/auth/me/",
                "description": "Retrieve the signed-in user's profile.",
            },
            {
                "method": "POST",
                "path": "/api/auth/change-password/",
                "description": "Change the account password.",
            },
            {
                "method": "POST",
                "path": "/api/auth/password/forgot/",
                "description": "Request a password-reset OTP by email.",
            },
            {
                "method": "POST",
                "path": "/api/auth/password/verify-otp/",
                "description": "Verify the password-reset OTP.",
            },
            {
                "method": "POST",
                "path": "/api/auth/password/reset/",
                "description": "Set a new password with a verified token.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/pin/setup/",
                "description": "Create a transaction PIN.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/pin/verify/",
                "description": "Verify a transaction PIN.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/authenticator/setup/",
                "description": "Provision a TOTP authenticator.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/authenticator/verify/",
                "description": "Verify a TOTP authenticator code.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/pin_reset/request_otp/",
                "description": "Request a PIN-reset OTP.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/pin_reset/verify_otp/",
                "description": "Verify the PIN-reset OTP.",
            },
            {
                "method": "POST",
                "path": "/api/auth/security/pin_reset/reset_pin/",
                "description": "Set a new transaction PIN.",
            },
            {
                "method": "GET",
                "path": "/api/auth/app-versions/",
                "description": "List registered mobile app releases.",
            },
        ],
    },
    {
        "name": "Accounts",
        "base": "/api/accounts/",
        "items": [
            {
                "method": "GET",
                "path": "/api/accounts/",
                "description": "List the signed-in user's accounts.",
            },
            {
                "method": "POST",
                "path": "/api/accounts/",
                "description": "Create an account.",
            },
            {
                "method": "GET",
                "path": "/api/accounts/{id}/",
                "description": "Retrieve a single account.",
            },
            {
                "method": "PATCH",
                "path": "/api/accounts/{id}/",
                "description": "Update an account.",
            },
            {
                "method": "DELETE",
                "path": "/api/accounts/{id}/",
                "description": "Delete an account.",
            },
        ],
    },
    {
        "name": "Transactions",
        "base": "/api/transactions/",
        "items": [
            {
                "method": "GET",
                "path": "/api/transactions/",
                "description": "List transactions (paginated).",
            },
            {
                "method": "POST",
                "path": "/api/transactions/",
                "description": "Record income, an expense or a transfer.",
            },
            {
                "method": "GET",
                "path": "/api/transactions/{id}/",
                "description": "Retrieve a transaction.",
            },
            {
                "method": "PATCH",
                "path": "/api/transactions/{id}/",
                "description": "Update a transaction and its balance effects.",
            },
            {
                "method": "DELETE",
                "path": "/api/transactions/{id}/",
                "description": "Delete a transaction and reverse its effect.",
            },
            {
                "method": "GET",
                "path": "/api/transactions/stats/",
                "description": "Totals and breakdown for a period.",
            },
            {
                "method": "GET",
                "path": "/api/transactions/account/{account_id}/",
                "description": "Transactions for a single account.",
            },
        ],
    },
    {
        "name": "Categories",
        "base": "/api/categories/",
        "items": [
            {
                "method": "GET",
                "path": "/api/categories/",
                "description": "List categories.",
            },
            {
                "method": "POST",
                "path": "/api/categories/",
                "description": "Create a category.",
            },
            {
                "method": "PATCH",
                "path": "/api/categories/{id}/",
                "description": "Update a category.",
            },
            {
                "method": "DELETE",
                "path": "/api/categories/{id}/",
                "description": "Delete a category.",
            },
        ],
    },
    {
        "name": "Businesses",
        "base": "/api/businesses/",
        "items": [
            {
                "method": "GET",
                "path": "/api/businesses/",
                "description": "List businesses.",
            },
            {
                "method": "POST",
                "path": "/api/businesses/",
                "description": "Create a business.",
            },
            {
                "method": "GET",
                "path": "/api/businesses/{id}/",
                "description": "Retrieve a business.",
            },
            {
                "method": "PATCH",
                "path": "/api/businesses/{id}/",
                "description": "Update a business.",
            },
            {
                "method": "DELETE",
                "path": "/api/businesses/{id}/",
                "description": "Deactivate a business. History is preserved.",
            },
            {
                "method": "GET",
                "path": "/api/businesses/{id}/transactions/",
                "description": "Transactions recorded under a business.",
            },
            {
                "method": "GET",
                "path": "/api/businesses/{id}/performance/",
                "description": "Income, expenses and performance summary.",
            },
        ],
    },
    {
        "name": "Loans",
        "base": "/api/loans/",
        "items": [
            {
                "method": "GET",
                "path": "/api/loans/",
                "description": "List loans.",
            },
            {
                "method": "POST",
                "path": "/api/loans/",
                "description": "Record money lent or borrowed.",
            },
            {
                "method": "GET",
                "path": "/api/loans/{id}/",
                "description": "Retrieve a loan.",
            },
            {
                "method": "PATCH",
                "path": "/api/loans/{id}/",
                "description": "Update a loan.",
            },
            {
                "method": "DELETE",
                "path": "/api/loans/{id}/",
                "description": "Remove a loan.",
            },
            {
                "method": "POST",
                "path": "/api/loans/{id}/payment/",
                "description": "Record a loan repayment.",
            },
        ],
    },
    {
        "name": "Financial Reminders",
        "base": "/api/financial-reminders/",
        "items": [
            {
                "method": "GET",
                "path": "/api/financial-reminders/",
                "description": "List reminders with due and overdue flags.",
            },
            {
                "method": "POST",
                "path": "/api/financial-reminders/",
                "description": "Create a reminder.",
            },
            {
                "method": "GET",
                "path": "/api/financial-reminders/{id}/",
                "description": "Retrieve a reminder.",
            },
            {
                "method": "PATCH",
                "path": "/api/financial-reminders/{id}/",
                "description": "Update a reminder.",
            },
            {
                "method": "DELETE",
                "path": "/api/financial-reminders/{id}/",
                "description": "Delete a reminder.",
            },
            {
                "method": "POST",
                "path": "/api/financial-reminders/{id}/complete/",
                "description": "Mark complete and spawn the next occurrence.",
            },
            {
                "method": "POST",
                "path": "/api/financial-reminders/{id}/reopen/",
                "description": "Reopen a completed reminder.",
            },
            {
                "method": "POST",
                "path": "/api/financial-reminders/sync/",
                "description": "Send any due reminders for this device.",
            },
            {
                "method": "POST",
                "path": "/api/financial-reminders/devices/register/",
                "description": "Register a push notification token.",
            },
        ],
    },
    {
        "name": "Dashboard & Operations",
        "base": "/api/dashboard/",
        "items": [
            {
                "method": "GET",
                "path": "/api/dashboard/",
                "description": (
                    "Balance, monthly summary, loans, upcoming events and "
                    "recent activity."
                ),
            },
            {
                "method": "POST",
                "path": "/api/tasks/run-reminders/",
                "description": "Secured cron entry point for reminder delivery.",
            },
        ],
    },
]


def api_home(request):
    """Render the public API overview page at ``/api/``."""

    endpoint_count = sum(
        len(group["items"]) for group in ENDPOINT_GROUPS
    )

    context = {
        "api_base_url": request.build_absolute_uri("/api/"),
        "modules": MODULES,
        "endpoint_groups": ENDPOINT_GROUPS,
        "module_count": len(MODULES),
        "endpoint_count": endpoint_count,
    }

    return render(request, "api_home.html", context)
