from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    """Support view of accounts.

    People sign in with a phone number and a one-time code, so most accounts have no
    usable password. Accounts are created by signing in, by adding a member, or with
    `createsuperuser`; the staff and superuser flags are not editable here, so this
    page cannot be used to hand out admin access.
    """

    list_display = ("phone_number", "full_name", "is_active", "is_staff", "is_superuser", "date_joined")
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("phone_number", "full_name", "email")
    ordering = ("phone_number",)
    fields = (
        "phone_number",
        "full_name",
        "email",
        "is_active",
        "is_staff",
        "is_superuser",
        "date_joined",
        "last_login",
    )
    readonly_fields = ("phone_number", "is_staff", "is_superuser", "date_joined", "last_login")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
