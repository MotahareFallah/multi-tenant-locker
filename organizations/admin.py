from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.db.models import Count, Q

from accounts.phone import normalize_phone_number

from .crypto import encrypt_secret
from .models import (
    ExternalIdentity,
    IdentityProvider,
    Membership,
    Organization,
    Role,
)
from .services import (
    LastAdminError,
    change_role,
    create_organization_with_admin,
    deactivate_member,
    reactivate_member,
)


class OrganizationAddForm(forms.ModelForm):
    """Name, slug and the phone number of the organization's first admin."""

    admin_phone = forms.CharField(
        label="First admin's mobile number",
        help_text=(
            "They sign in with a one-time code sent to this number and manage the "
            "organization from the staff panel."
        ),
        max_length=32,
    )

    class Meta:
        model = Organization
        fields = ("name", "slug")

    def clean_admin_phone(self):
        return normalize_phone_number(self.cleaned_data["admin_phone"])


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    """A platform operator's view of the organizations.

    A new organization is made by the same service as the `create_organization`
    command: it gets its own schema and a first admin. Afterwards only the name can
    be edited: the slug is part of every API address and the schema name ties the
    organization to its data. An organization is never deleted here, because its
    schema would be left behind.
    """

    list_display = ("name", "slug", "schema_name", "active_members", "created_at")
    search_fields = ("name", "slug")
    ordering = ("name",)
    fields = ("name", "slug", "schema_name", "created_at")
    readonly_fields = ("slug", "schema_name", "created_at")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _active_members=Count("memberships", filter=Q(memberships__is_active=True))
        )

    @admin.display(description="Active members", ordering="_active_members")
    def active_members(self, obj):
        return obj._active_members

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("name", "slug", "admin_phone")
        return super().get_fields(request, obj)

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        return super().get_readonly_fields(request, obj)

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = OrganizationAddForm
        return super().get_form(request, obj, **kwargs)

    def save_model(self, request, obj, form, change):
        if change:
            super().save_model(request, obj, form, change)
            return
        created = create_organization_with_admin(
            name=form.cleaned_data["name"],
            slug=form.cleaned_data["slug"],
            admin_phone=form.cleaned_data["admin_phone"],
        )
        # Let the admin carry on with the organization the service made.
        obj.pk = created.pk
        obj.schema_name = created.schema_name
        obj.created_at = created.created_at
        obj._state.adding = False
        obj._state.db = created._state.db

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    """Who may do what in which organization.

    There is no edit form: every change goes through the same services as the API,
    so the rule that an organization keeps at least one active admin cannot be
    bypassed from here.
    """

    list_display = ("user", "organization", "role", "is_active", "created_at")
    list_filter = ("role", "is_active", "organization")
    search_fields = (
        "user__phone_number",
        "user__full_name",
        "organization__name",
        "organization__slug",
    )
    ordering = ("organization__name", "user__phone_number")
    list_select_related = ("user", "organization")
    actions = ["make_admin", "make_operator", "deactivate", "reactivate"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_manage_permission(self, request):
        return request.user.is_superuser

    def _apply(self, request, queryset, change):
        done = 0
        for membership in queryset.select_related("user", "organization"):
            try:
                change(membership)
            except LastAdminError:
                self.message_user(
                    request,
                    f"{membership.user} is the last active admin of "
                    f"{membership.organization}; not changed.",
                    messages.ERROR,
                )
            else:
                done += 1
        if done:
            self.message_user(
                request, f"Updated {done} member{'s' if done != 1 else ''}.", messages.SUCCESS
            )

    @admin.action(description="Make admin", permissions=["manage"])
    def make_admin(self, request, queryset):
        self._apply(request, queryset, lambda m: change_role(m, Role.ADMIN))

    @admin.action(description="Make operator", permissions=["manage"])
    def make_operator(self, request, queryset):
        self._apply(request, queryset, lambda m: change_role(m, Role.OPERATOR))

    @admin.action(description="Deactivate", permissions=["manage"])
    def deactivate(self, request, queryset):
        self._apply(request, queryset, deactivate_member)

    @admin.action(description="Reactivate", permissions=["manage"])
    def reactivate(self, request, queryset):
        self._apply(request, queryset, reactivate_member)


class SuperuserOnlyMixin:
    """Single sign-on settings are for platform operators only."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


class IdentityProviderForm(forms.ModelForm):
    client_secret = forms.CharField(
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Write only. Leave it empty to keep the stored secret.",
    )

    class Meta:
        model = IdentityProvider
        # The admin adds `organization` and `issuer` (and reads the issuer as
        # https). Building them here would warn when this module is imported.
        fields = ["client_id", "allowed_email_domains", "is_enabled"]

    def clean_client_secret(self):
        value = self.cleaned_data["client_secret"]
        if value:
            try:
                encrypt_secret(value)
            except ImproperlyConfigured as exc:
                raise forms.ValidationError(str(exc)) from exc
        return value


@admin.register(IdentityProvider)
class IdentityProviderAdmin(SuperuserOnlyMixin, admin.ModelAdmin):
    form = IdentityProviderForm
    # An address typed without a scheme is read as https.
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    list_display = (
        "organization",
        "issuer",
        "is_enabled",
        "secret_is_set",
        "updated_at",
    )
    list_filter = ("is_enabled",)
    list_select_related = ("organization",)
    search_fields = ("organization__name", "organization__slug", "issuer")

    @admin.display(boolean=True, description="Client secret set")
    def secret_is_set(self, obj):
        return obj.has_client_secret

    def get_fields(self, request, obj=None):
        return [
            "organization",
            "issuer",
            "client_id",
            "client_secret",
            "allowed_email_domains",
            "is_enabled",
        ]

    def get_readonly_fields(self, request, obj=None):
        # What an identity is tied to does not change: a new issuer is a new provider.
        return ("organization", "issuer") if obj else ()

    def save_model(self, request, obj, form, change):
        secret = form.cleaned_data.get("client_secret")
        if secret:
            obj.client_secret = secret
        super().save_model(request, obj, form, change)


@admin.register(ExternalIdentity)
class ExternalIdentityAdmin(SuperuserOnlyMixin, admin.ModelAdmin):
    list_display = ("provider", "subject", "user", "created_at")
    list_select_related = ("provider__organization", "user")
    search_fields = ("subject", "user__phone_number")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
