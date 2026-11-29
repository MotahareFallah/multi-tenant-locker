import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

User = get_user_model()
PASSWORD = "a-long-test-password-1"


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser("+989123456780", PASSWORD)


def test_natural_key_lookup_accepts_the_local_form(superuser):
    assert User.objects.get_by_natural_key("09123456780") == superuser


@pytest.mark.parametrize("raw", ["", "abc", "09123456781"])
def test_natural_key_lookup_of_an_unknown_or_invalid_number_is_does_not_exist(superuser, raw):
    with pytest.raises(User.DoesNotExist):
        User.objects.get_by_natural_key(raw)


def test_admin_sign_in_accepts_the_local_form(client, superuser):
    response = client.post(
        "/admin/login/",
        {"username": "09123456780", "password": PASSWORD, "next": "/admin/"},
    )
    assert response.status_code == 302
    assert response.url == "/admin/"


def test_createsuperuser_reports_a_taken_number_given_in_the_local_form(superuser, monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", PASSWORD)
    with pytest.raises(CommandError, match="already taken"):
        call_command("createsuperuser", interactive=False, phone_number="09123456780")
    assert User.objects.count() == 1
