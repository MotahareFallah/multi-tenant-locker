import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model

from organizations.models import ExternalIdentity, IdentityProvider
from tests.helpers import make_org_row

User = get_user_model()

pytestmark = pytest.mark.django_db

PASSWORD = "a-long-test-password-1"
ADD = "/admin/organizations/identityprovider/add/"


@pytest.fixture(autouse=True)
def key(settings):
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()


@pytest.fixture
def operator(client):
    user = User.objects.create_superuser("+989120000201", PASSWORD)
    client.force_login(user)
    return user


def add_data(organization, **extra):
    data = {
        "organization": organization.pk,
        "issuer": "https://login.example.com",
        "client_id": "locker",
        "client_secret": "s3cret-value",
        "allowed_email_domains": "",
        "is_enabled": "on",
    }
    data.update(extra)
    return data


def change_url(provider):
    return f"/admin/organizations/identityprovider/{provider.pk}/change/"


def make_provider(slug="idp-admin", secret="s3cret-value"):
    provider = IdentityProvider.objects.create(
        organization=make_org_row(slug),
        issuer="https://login.example.com",
        client_id="locker",
    )
    provider.client_secret = secret
    provider.save()
    return provider


def test_adding_a_provider_stores_the_secret_encrypted(client, operator):
    organization = make_org_row("idp-add")
    response = client.post(ADD, add_data(organization))
    assert response.status_code == 302
    provider = IdentityProvider.objects.get(organization=organization)
    assert provider.client_secret == "s3cret-value"
    assert "s3cret-value" not in provider.client_secret_encrypted


def test_the_change_page_never_shows_the_secret(client, operator):
    provider = make_provider("idp-show")
    response = client.get(change_url(provider))
    assert response.status_code == 200
    assert "s3cret-value" not in response.content.decode()
    assert provider.client_secret_encrypted not in response.content.decode()


def test_an_empty_secret_keeps_the_stored_one(client, operator):
    provider = make_provider("idp-keep")
    response = client.post(
        change_url(provider),
        {
            "client_id": "renamed",
            "client_secret": "",
            "allowed_email_domains": "",
            "is_enabled": "on",
        },
    )
    assert response.status_code == 302
    provider.refresh_from_db()
    assert provider.client_id == "renamed"
    assert provider.client_secret == "s3cret-value"


def test_a_new_secret_replaces_the_stored_one(client, operator):
    provider = make_provider("idp-replace")
    client.post(
        change_url(provider),
        {
            "client_id": "locker",
            "client_secret": "another-secret",
            "allowed_email_domains": "",
            "is_enabled": "on",
        },
    )
    provider.refresh_from_db()
    assert provider.client_secret == "another-secret"


def test_the_issuer_cannot_be_changed_afterwards(client, operator):
    provider = make_provider("idp-issuer")
    client.post(
        change_url(provider),
        {
            "issuer": "https://evil.example.com",
            "client_id": "locker",
            "client_secret": "",
            "allowed_email_domains": "",
            "is_enabled": "on",
        },
    )
    provider.refresh_from_db()
    assert provider.issuer == "https://login.example.com"


def test_a_plain_http_issuer_is_refused(client, operator, settings):
    settings.DEBUG = False
    organization = make_org_row("idp-http")
    response = client.post(ADD, add_data(organization, issuer="http://login.example.com"))
    assert response.status_code == 200
    assert not IdentityProvider.objects.filter(organization=organization).exists()


def test_a_secret_cannot_be_saved_without_the_key(client, operator, settings):
    settings.SSO_SECRET_KEY = ""
    organization = make_org_row("idp-nokey")
    response = client.post(ADD, add_data(organization))
    assert response.status_code == 200
    assert not IdentityProvider.objects.filter(organization=organization).exists()


def test_a_provider_cannot_be_deleted(client, operator):
    provider = make_provider("idp-delete")
    response = client.get(f"/admin/organizations/identityprovider/{provider.pk}/delete/")
    assert response.status_code == 403


def test_staff_who_are_not_superusers_cannot_open_it(client):
    staff = User.objects.create_user("+989120000202", PASSWORD, is_staff=True)
    client.force_login(staff)
    assert client.get("/admin/organizations/identityprovider/").status_code == 403
    assert client.get("/admin/organizations/externalidentity/").status_code == 403


def test_external_identities_are_read_only(client, operator):
    provider = make_provider("idp-identity")
    ExternalIdentity.objects.create(provider=provider, subject="sub-1", user=operator)
    assert client.get("/admin/organizations/externalidentity/").status_code == 200
    assert client.get("/admin/organizations/externalidentity/add/").status_code == 403
