from cryptography.fernet import Fernet
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register

GENERATE_HINT = (
    'Generate one with: python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)


def _setting(name, default=""):
    return getattr(settings, name, default)


@register(Tags.security, deploy=True)
def sso_secret_key_is_usable(app_configs, **kwargs):
    key = _setting("SSO_SECRET_KEY")
    if not key:
        # Only a warning: a deployment without single sign-on does not need a key.
        return [
            Warning(
                "SSO_SECRET_KEY is not set, so no organization can use single sign-on.",
                hint=GENERATE_HINT,
                id="organizations.W001",
            )
        ]
    try:
        Fernet(key)
    except (ValueError, TypeError):
        return [
            Error(
                "SSO_SECRET_KEY is not a valid Fernet key.",
                hint=GENERATE_HINT,
                id="organizations.E001",
            )
        ]
    if key in (_setting("SECRET_KEY"), _setting("OTP_HMAC_KEY")):
        return [
            Error(
                "SSO_SECRET_KEY must differ from SECRET_KEY and OTP_HMAC_KEY.",
                id="organizations.E002",
            )
        ]
    return []
