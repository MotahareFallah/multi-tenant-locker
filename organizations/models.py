from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django_tenants.models import TenantMixin

from .crypto import decrypt_secret, encrypt_secret

slug_validator = RegexValidator(
    r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    "Use lowercase letters, digits and single hyphens.",
)


class Organization(TenantMixin):
    """A tenant: one PostgreSQL schema per organization (see ADR-0002)."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=63, unique=True, validators=[slug_validator])
    created_at = models.DateTimeField(auto_now_add=True)

    # Create the schema on first save; never drop data automatically.
    auto_create_schema = True
    auto_drop_schema = False

    def __str__(self):
        return self.name


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    OPERATOR = "operator", "Operator"


class Membership(models.Model):
    """What a user may do in one organization. Lives in the public schema.

    Verifying a phone number proves ownership only; every organization permission
    comes from a row here.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,  # deactivate users instead of deleting them
        related_name="memberships",
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    # The work email this person signs in with through the organization's own
    # identity provider (ADR-0005). Empty: no single sign-on for this member.
    sso_email = models.EmailField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "organization"],
                name="organizations_one_membership_per_user_org",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values),
                name="organizations_membership_role_valid",
            ),
            # One work email belongs to one member of an organization, whatever its case.
            models.UniqueConstraint(
                Lower("sso_email"),
                "organization",
                condition=~models.Q(sso_email=""),
                name="organizations_sso_email_unique_per_org",
            ),
        ]

    def __str__(self):
        return f"{self.user_id} @ {self.organization_id} ({self.role})"


class IdentityProvider(models.Model):
    """The OpenID Connect provider of one organization (ADR-0005).

    Only a platform operator sets it up. The client secret is stored encrypted and is
    never returned: read it through `client_secret`, set it the same way.
    """

    organization = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="identity_provider"
    )
    issuer = models.URLField(max_length=255)
    client_id = models.CharField(max_length=255)
    client_secret_encrypted = models.TextField(blank=True, default="")
    # Comma separated. Empty: any verified email the provider vouches for.
    allowed_email_domains = models.CharField(max_length=255, blank=True, default="")
    is_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.organization_id}: {self.issuer}"

    @property
    def client_secret(self):
        if not self.client_secret_encrypted:
            return ""
        return decrypt_secret(self.client_secret_encrypted)

    @client_secret.setter
    def client_secret(self, value):
        self.client_secret_encrypted = encrypt_secret(value) if value else ""

    @property
    def has_client_secret(self):
        return bool(self.client_secret_encrypted)

    @property
    def email_domains(self):
        return [
            domain.strip().lower()
            for domain in self.allowed_email_domains.split(",")
            if domain.strip()
        ]

    def clean(self):
        super().clean()
        parsed = urlparse(self.issuer)
        local = parsed.hostname in ("localhost", "127.0.0.1")
        if parsed.scheme == "https":
            return
        if parsed.scheme == "http" and local and settings.DEBUG:
            return
        raise ValidationError({"issuer": "Use an https address."})


class ExternalIdentity(models.Model):
    """A person known to an organization's provider, linked to a user.

    Created by the first successful sign-in. Later sign-ins match `subject`, never
    the email, because emails change and are reused.
    """

    provider = models.ForeignKey(
        IdentityProvider, on_delete=models.CASCADE, related_name="identities"
    )
    subject = models.CharField(max_length=255)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="external_identities",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "subject"],
                name="organizations_one_identity_per_provider_subject",
            ),
            models.UniqueConstraint(
                fields=["provider", "user"],
                name="organizations_one_identity_per_provider_user",
            ),
        ]

    def __str__(self):
        return f"{self.provider_id}: {self.subject} -> {self.user_id}"
