from django.contrib import admin

from .models import OTPChallenge, User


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


@admin.register(OTPChallenge)
class OTPChallengeAdmin(admin.ModelAdmin):
    """Why can't this person sign in? A read-only look at one-time code challenges.

    The code itself is stored only as a hash and is never shown. Old challenges are
    removed by the `purge_otp_challenges` command, not from here.
    """

    list_display = (
        "phone_number",
        "purpose",
        "attempts",
        "created_at",
        "expires_at",
        "closed_at",
        "closed_reason",
    )
    list_filter = ("purpose", "closed_reason")
    search_fields = ("phone_number",)
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    exclude = ("code_hash",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
