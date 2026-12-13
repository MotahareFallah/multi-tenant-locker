from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django_tenants.utils import schema_context

from lockers.models import Locker
from organizations.models import Organization
from parcels.models import Parcel, ParcelStatus

SLUG = "seed-demo-test"
PHONE = "09120000077"


@pytest.fixture
def cleanup():
    yield
    for organization in Organization.objects.filter(slug=SLUG):
        organization.delete(force_drop=True)


def run(**kwargs):
    out = StringIO()
    call_command("seed_demo", phone=PHONE, slug=SLUG, stdout=out, **kwargs)
    return out.getvalue()


def test_it_refuses_to_run_when_debug_is_off(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError, match="DEBUG"):
        run()


def test_it_rejects_an_invalid_phone_number(settings):
    settings.DEBUG = True
    with pytest.raises(CommandError):
        call_command("seed_demo", phone="abc", slug=SLUG)


@pytest.mark.django_db(transaction=True)
def test_it_creates_lockers_and_parcels_in_three_states(settings, cleanup):
    settings.DEBUG = True
    output = run()
    organization = Organization.objects.get(slug=SLUG)
    with schema_context(organization.schema_name):
        assert Locker.objects.count() == 2
        statuses = set(Parcel.objects.values_list("status", flat=True))
    assert statuses == {
        ParcelStatus.CREATED,
        ParcelStatus.STORED,
        ParcelStatus.READY_FOR_PICKUP,
    }
    assert "pickup code" in output


@pytest.mark.django_db(transaction=True)
def test_a_second_run_changes_nothing(settings, cleanup):
    settings.DEBUG = True
    run()
    output = run()
    organization = Organization.objects.get(slug=SLUG)
    with schema_context(organization.schema_name):
        assert Parcel.objects.count() == 3
    assert "nothing changed" in output


@pytest.mark.django_db(transaction=True)
def test_force_runs_with_debug_off(settings, cleanup):
    settings.DEBUG = False
    run(force=True)
    assert Organization.objects.filter(slug=SLUG).exists()
