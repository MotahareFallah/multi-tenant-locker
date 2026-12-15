import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from organizations.crypto import SecretDecryptionError, decrypt_secret, encrypt_secret


@pytest.fixture(autouse=True)
def key(settings):
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()


def test_a_secret_survives_a_round_trip():
    assert decrypt_secret(encrypt_secret("s3cret-value")) == "s3cret-value"


def test_the_stored_value_does_not_contain_the_secret():
    assert "s3cret-value" not in encrypt_secret("s3cret-value")


def test_the_same_secret_is_encrypted_differently_each_time():
    assert encrypt_secret("s3cret-value") != encrypt_secret("s3cret-value")


def test_another_key_cannot_read_it(settings):
    token = encrypt_secret("s3cret-value")
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()
    with pytest.raises(SecretDecryptionError):
        decrypt_secret(token)


def test_a_changed_value_cannot_be_read():
    token = encrypt_secret("s3cret-value")
    with pytest.raises(SecretDecryptionError):
        decrypt_secret(token[:-4] + "AAAA")


def test_a_missing_key_is_a_configuration_error(settings):
    settings.SSO_SECRET_KEY = ""
    with pytest.raises(ImproperlyConfigured):
        encrypt_secret("s3cret-value")


def test_a_key_that_is_not_a_fernet_key_is_a_configuration_error(settings):
    settings.SSO_SECRET_KEY = "too-short"
    with pytest.raises(ImproperlyConfigured):
        encrypt_secret("s3cret-value")
