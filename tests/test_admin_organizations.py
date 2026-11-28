import re

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.urls import reverse

from organizations.models import Membership, Organization, Role
from organizations.services import add_member
from tests.helpers import make_org_row

pytestmark = pytest.mark.django_db

PASSWORD = "a-test-only-password"
NEW_ORGANIZATION = {"name": "Zed", "slug": "zed", "admin_phone": "+989120000010"}


@pytest.fixture
def staff_client(client):
    superuser = get_user_model().objects.create_superuser("+989120009999", PASSWORD)
    client.force_login(superuser)
    return client


def schema_names():
    with connection.cursor() as cursor:
        cursor.execute("SELECT schema_name FROM information_schema.schemata")
        return {row[0] for row in cursor.fetchall()}


def join(organization, number, role):
    user = get_user_model().objects.create(phone_number=f"+98912000{number:04d}")
    return add_member(organization=organization, user=user, role=role)


def fresh(membership):
    return Membership.objects.get(pk=membership.pk)


def post_new(client, **changes):
    return client.post(
        reverse("admin:organizations_organization_add"), {**NEW_ORGANIZATION, **changes}
    )


def run_action(client, action, *memberships):
    response = client.post(
        reverse("admin:organizations_membership_changelist"),
        {
            "action": action,
            "index": 0,
            "_selected_action": [membership.pk for membership in memberships],
        },
        follow=True,
    )
    return [str(message) for message in response.context["messages"]]


def test_the_list_counts_each_organizations_active_members(staff_client):
    organization = make_org_row("acme")
    join(organization, 1, Role.ADMIN)
    gone = join(organization, 2, Role.OPERATOR)
    Membership.objects.filter(pk=gone.pk).update(is_active=False)
    response = staff_client.get(reverse("admin:organizations_organization_changelist"))
    counts = [org._active_members for org in response.context["cl"].result_list]
    assert counts == [1]


def test_only_the_name_of_an_organization_can_be_changed(staff_client):
    organization = make_org_row("acme")
    response = staff_client.post(
        reverse("admin:organizations_organization_change", args=[organization.pk]),
        {"name": "New name", "slug": "hacked", "schema_name": "org_hacked"},
    )
    assert response.status_code == 302
    organization.refresh_from_db()
    assert (organization.name, organization.slug, organization.schema_name) == (
        "New name",
        "acme",
        "org_acme",
    )


def test_an_organization_cannot_be_deleted_in_the_admin(staff_client):
    organization = make_org_row("acme")
    url = reverse("admin:organizations_organization_delete", args=[organization.pk])
    assert staff_client.get(url).status_code == 403


@pytest.mark.parametrize(
    "changes, field",
    [
        ({"slug": "acme"}, "slug"),
        ({"slug": "Bad Slug!"}, "slug"),
        ({"admin_phone": "123"}, "admin_phone"),
    ],
)
def test_a_bad_new_organization_is_refused_and_nothing_is_created(
    staff_client, changes, field
):
    make_org_row("acme")
    before = schema_names()
    response = post_new(staff_client, **changes)
    assert response.status_code == 200
    assert field in response.context["adminform"].form.errors
    assert Organization.objects.count() == 1
    assert schema_names() == before


@pytest.mark.django_db(transaction=True)
def test_a_new_organization_gets_its_schema_and_its_first_admin(staff_client):
    try:
        response = post_new(staff_client, admin_phone="09120000010")
        assert response.status_code == 302
        organization = Organization.objects.get(slug="zed")
        assert re.fullmatch(r"org_[0-9a-f]{12}", organization.schema_name)
        assert organization.schema_name in schema_names()
        membership = Membership.objects.get(organization=organization)
        assert membership.user.phone_number == "+989120000010"
        assert membership.role == Role.ADMIN
        assert membership.is_active
    finally:
        for organization in Organization.objects.all():
            organization.delete(force_drop=True)


def test_the_only_admin_cannot_be_deactivated_from_the_admin(staff_client):
    admin = join(make_org_row("acme"), 1, Role.ADMIN)
    messages = run_action(staff_client, "deactivate", admin)
    assert any("last active admin" in message for message in messages)
    assert fresh(admin).is_active


def test_the_only_admin_cannot_be_made_an_operator_from_the_admin(staff_client):
    admin = join(make_org_row("acme"), 1, Role.ADMIN)
    messages = run_action(staff_client, "make_operator", admin)
    assert any("last active admin" in message for message in messages)
    assert fresh(admin).role == Role.ADMIN


def test_an_admin_can_be_deactivated_when_another_remains(staff_client):
    organization = make_org_row("acme")
    first = join(organization, 1, Role.ADMIN)
    join(organization, 2, Role.ADMIN)
    assert run_action(staff_client, "deactivate", first) == ["Updated 1 member."]
    assert not fresh(first).is_active


def test_deactivating_every_admin_at_once_keeps_one(staff_client):
    organization = make_org_row("acme")
    first = join(organization, 1, Role.ADMIN)
    second = join(organization, 2, Role.ADMIN)
    messages = run_action(staff_client, "deactivate", first, second)
    assert any("last active admin" in message for message in messages)
    assert [fresh(first).is_active, fresh(second).is_active].count(True) == 1


def test_an_operator_can_be_promoted_deactivated_and_reactivated(staff_client):
    organization = make_org_row("acme")
    join(organization, 1, Role.ADMIN)
    operator = join(organization, 2, Role.OPERATOR)
    run_action(staff_client, "make_admin", operator)
    assert fresh(operator).role == Role.ADMIN
    run_action(staff_client, "deactivate", operator)
    assert not fresh(operator).is_active
    run_action(staff_client, "reactivate", operator)
    assert fresh(operator).is_active


def test_memberships_cannot_be_added_changed_or_deleted_with_a_form(staff_client):
    member = join(make_org_row("acme"), 1, Role.ADMIN)
    assert staff_client.get(reverse("admin:organizations_membership_add")).status_code == 403
    change = reverse("admin:organizations_membership_change", args=[member.pk])
    assert staff_client.post(change, {"role": "operator"}).status_code == 403
    delete = reverse("admin:organizations_membership_delete", args=[member.pk])
    assert staff_client.get(delete).status_code == 403
    assert fresh(member).role == Role.ADMIN
