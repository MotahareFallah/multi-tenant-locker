from django import forms
from django.contrib import admin
from django.db.models import Count, Q

from accounts.phone import normalize_phone_number

from .models import Organization
from .services import create_organization_with_admin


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
