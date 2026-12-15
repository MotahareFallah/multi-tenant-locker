from cryptography.fernet import Fernet

from organizations.checks import sso_secret_key_is_usable


def ids(messages):
    return [message.id for message in messages]


def test_an_unset_key_only_warns(settings):
    settings.SSO_SECRET_KEY = ""
    assert ids(sso_secret_key_is_usable(None)) == ["organizations.W001"]


def test_a_key_that_is_not_a_fernet_key_is_an_error(settings):
    settings.SSO_SECRET_KEY = "too-short"
    assert ids(sso_secret_key_is_usable(None)) == ["organizations.E001"]


def test_reusing_the_secret_key_is_an_error(settings):
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()
    settings.SECRET_KEY = settings.SSO_SECRET_KEY
    assert ids(sso_secret_key_is_usable(None)) == ["organizations.E002"]


def test_reusing_the_otp_key_is_an_error(settings):
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()
    settings.OTP_HMAC_KEY = settings.SSO_SECRET_KEY
    assert ids(sso_secret_key_is_usable(None)) == ["organizations.E002"]


def test_a_fresh_fernet_key_passes(settings):
    settings.SSO_SECRET_KEY = Fernet.generate_key().decode()
    assert sso_secret_key_is_usable(None) == []
