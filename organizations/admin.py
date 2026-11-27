from django.contrib import admin
from django.db.models import Count, Q

from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    """A platform operator's view of the organizations.

    Only the name can be edited: the slug is part of every API address and the
    schema name ties the organization to its data. An organization is never deleted
    here, because its schema would be left behind.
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

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
