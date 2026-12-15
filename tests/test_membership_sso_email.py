import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from organizations.models import Membership, Role
from tests.helpers import make_org_row

User = get_user_model()

pytestmark = pytest.mark.django_db


def member(organization, phone, email=""):
    user = User.objects.create_user(phone_number=phone)
    return Membership.objects.create(
        user=user, organization=organization, role=Role.OPERATOR, sso_email=email
    )


def test_members_without_a_work_email_do_not_collide():
    organization = make_org_row("sso-empty")
    member(organization, "09120000101")
    member(organization, "09120000102")
    assert Membership.objects.filter(organization=organization).count() == 2


def test_a_work_email_belongs_to_one_member_per_organization_whatever_its_case():
    organization = make_org_row("sso-unique")
    member(organization, "09120000103", "Ann@Corp.example")
    with pytest.raises(IntegrityError), transaction.atomic():
        member(organization, "09120000104", "ann@corp.example")


def test_two_organizations_can_hold_the_same_work_email():
    member(make_org_row("sso-one"), "09120000105", "ann@corp.example")
    member(make_org_row("sso-two"), "09120000106", "ann@corp.example")
    assert Membership.objects.filter(sso_email="ann@corp.example").count() == 2
