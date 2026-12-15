import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from organizations.models import ExternalIdentity, IdentityProvider
from tests.helpers import make_org_row

User = get_user_model()

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def key(settings):
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()


def provider(slug="idp-a", **kwargs):
    fields = {"issuer": "https://login.example.com", "client_id": "locker"}
    fields.update(kwargs)
    return IdentityProvider.objects.create(organization=make_org_row(slug), **fields)


def user(phone):
    return User.objects.create_user(phone_number=phone)


def test_the_client_secret_survives_a_save():
    idp = provider("idp-secret")
    idp.client_secret = "s3cret-value"
    idp.save()
    idp.refresh_from_db()
    assert idp.client_secret == "s3cret-value"
    assert idp.has_client_secret


def test_the_stored_value_is_not_the_secret():
    idp = provider("idp-stored")
    idp.client_secret = "s3cret-value"
    idp.save()
    stored = IdentityProvider.objects.values_list(
        "client_secret_encrypted", flat=True
    ).get(pk=idp.pk)
    assert stored
    assert "s3cret-value" not in stored


def test_a_provider_without_a_secret_reads_as_empty():
    idp = provider("idp-empty")
    assert idp.client_secret == ""
    assert not idp.has_client_secret


def test_an_organization_has_at_most_one_provider():
    idp = provider("idp-once")
    with pytest.raises(IntegrityError), transaction.atomic():
        IdentityProvider.objects.create(
            organization=idp.organization,
            issuer="https://other.example.com",
            client_id="other",
        )


def test_an_https_issuer_is_accepted():
    IdentityProvider(issuer="https://login.example.com", client_id="x").clean()


def test_a_plain_http_issuer_is_refused(settings):
    settings.DEBUG = False
    with pytest.raises(ValidationError):
        IdentityProvider(issuer="http://login.example.com", client_id="x").clean()


def test_plain_http_on_localhost_is_refused_outside_development(settings):
    settings.DEBUG = False
    with pytest.raises(ValidationError):
        IdentityProvider(issuer="http://localhost:8180/realms/x", client_id="x").clean()


def test_plain_http_on_localhost_is_accepted_in_development(settings):
    settings.DEBUG = True
    IdentityProvider(issuer="http://localhost:8180/realms/x", client_id="x").clean()


def test_a_plain_http_issuer_elsewhere_is_refused_even_in_development(settings):
    settings.DEBUG = True
    with pytest.raises(ValidationError):
        IdentityProvider(issuer="http://login.example.com", client_id="x").clean()


def test_the_allowed_email_domains_are_read_as_a_clean_list():
    idp = IdentityProvider(allowed_email_domains="Corp.example, other.example ,,")
    assert idp.email_domains == ["corp.example", "other.example"]


def test_a_subject_belongs_to_one_user_per_provider():
    idp = provider("idp-subject")
    ExternalIdentity.objects.create(
        provider=idp, subject="sub-1", user=user("09120000111")
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        ExternalIdentity.objects.create(
            provider=idp, subject="sub-1", user=user("09120000112")
        )


def test_a_user_has_one_identity_per_provider():
    idp = provider("idp-user")
    person = user("09120000113")
    ExternalIdentity.objects.create(provider=idp, subject="sub-1", user=person)
    with pytest.raises(IntegrityError), transaction.atomic():
        ExternalIdentity.objects.create(provider=idp, subject="sub-2", user=person)


def test_the_same_subject_can_exist_at_two_providers():
    person = user("09120000114")
    ExternalIdentity.objects.create(
        provider=provider("idp-one"), subject="sub-1", user=person
    )
    ExternalIdentity.objects.create(
        provider=provider("idp-two"), subject="sub-1", user=person
    )
    assert ExternalIdentity.objects.filter(subject="sub-1").count() == 2
