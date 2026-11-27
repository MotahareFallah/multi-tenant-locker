from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import OTPChallenge

pytestmark = pytest.mark.django_db

PASSWORD = "a-test-only-password"


def make_user(number):
    return get_user_model().objects.create(phone_number=f"+98912000{number:04d}")


def sign_in(client, phone, password):
    return client.post(
        reverse("admin:login"),
        {"username": phone, "password": password, "next": reverse("admin:index")},
    )


@pytest.fixture
def staff_client(client):
    superuser = get_user_model().objects.create_superuser("+989120009999", PASSWORD)
    client.force_login(superuser)
    return client


def test_a_superuser_signs_in_with_phone_number_and_password(client):
    superuser = get_user_model().objects.create_superuser("+989120009999", PASSWORD)
    response = sign_in(client, superuser.phone_number, PASSWORD)
    assert response.status_code == 302
    assert client.get(reverse("admin:index")).status_code == 200


def test_a_wrong_password_does_not_sign_in(client):
    superuser = get_user_model().objects.create_superuser("+989120009999", PASSWORD)
    response = sign_in(client, superuser.phone_number, "wrong")
    assert response.status_code == 200
    assert client.get(reverse("admin:index")).status_code == 302


def test_someone_who_signs_in_with_one_time_codes_cannot_use_the_admin(client):
    user = get_user_model().objects.create_user("+989120000001")
    assert not user.has_usable_password()
    response = sign_in(client, user.phone_number, "anything")
    assert response.status_code == 200
    assert client.get(reverse("admin:index")).status_code == 302


def test_a_signed_in_person_who_is_not_staff_is_sent_to_the_login_page(client):
    client.force_login(make_user(1))
    response = client.get(reverse("admin:index"))
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def test_users_can_be_searched_by_phone_number(staff_client):
    make_user(1)
    make_user(2)
    response = staff_client.get(reverse("admin:accounts_user_changelist"), {"q": "0001"})
    phones = [user.phone_number for user in response.context["cl"].result_list]
    assert phones == ["+989120000001"]


def test_the_user_form_cannot_hand_out_admin_access(staff_client):
    user = make_user(1)
    response = staff_client.post(
        reverse("admin:accounts_user_change", args=[user.pk]),
        {
            "full_name": "Ada",
            "email": "",
            "is_active": "on",
            "is_staff": "on",
            "is_superuser": "on",
        },
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.full_name == "Ada"
    assert not user.is_staff
    assert not user.is_superuser


def test_users_cannot_be_added_or_deleted_in_the_admin(staff_client):
    user = make_user(1)
    assert staff_client.get(reverse("admin:accounts_user_add")).status_code == 403
    delete = reverse("admin:accounts_user_delete", args=[user.pk])
    assert staff_client.get(delete).status_code == 403


def test_one_time_code_challenges_are_read_only_and_never_show_the_code_hash(
    staff_client,
):
    challenge = OTPChallenge.objects.create(
        phone_number="+989120000001",
        code_hash="hash-that-must-not-show",
        expires_at=timezone.now() + timedelta(minutes=2),
    )
    listing = staff_client.get(reverse("admin:accounts_otpchallenge_changelist"))
    assert listing.status_code == 200
    assert "+989120000001" in listing.content.decode()

    change = reverse("admin:accounts_otpchallenge_change", args=[challenge.pk])
    page = staff_client.get(change)
    assert page.status_code == 200
    assert "hash-that-must-not-show" not in page.content.decode()
    assert staff_client.post(change, {"attempts": "0"}).status_code == 403
    assert staff_client.get(reverse("admin:accounts_otpchallenge_add")).status_code == 403
