"""Sign-in: "keep me signed in" and the limit on repeated failed attempts."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse

pytestmark = pytest.mark.django_db

PASSWORD = "pass-1234567"


@pytest.fixture(autouse=True)
def fresh_counts():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def person(db):
    return get_user_model().objects.create_user(username="maya", password=PASSWORD)


def sign_in(client, password=PASSWORD, **extra):
    return client.post(reverse("login"), {"username": "maya", "password": password, **extra})


def test_sign_in_page_offers_keep_me_signed_in_and_the_theme_switch(client):
    page = client.get(reverse("login")).content.decode()
    assert 'name="remember"' in page and "Keep me signed in" in page and "data-theme-toggle" in page


def test_without_keep_me_signed_in_the_session_ends_with_the_browser(client, person):
    assert sign_in(client).status_code == 302
    assert client.session.get_expire_at_browser_close()


def test_keep_me_signed_in_keeps_the_session_for_the_configured_days(client, person, settings):
    assert sign_in(client, remember="1").status_code == 302
    assert not client.session.get_expire_at_browser_close()
    assert client.session.get_expiry_age() == settings.ANVIL["REMEMBER_ME_DAYS"] * 24 * 3600


def test_repeated_failures_lock_sign_in_without_checking_the_password(client, person, settings):
    limit = settings.ANVIL["LOGIN_MAX_FAILURES"]
    for _ in range(limit):
        assert sign_in(client, password="wrong-guess").status_code == 200
    locked = sign_in(client)  # even the right password waits while the limit holds
    assert locked.status_code == 429 and b"Too many failed sign-ins" in locked.content
    assert "_auth_user_id" not in client.session


def test_a_successful_sign_in_resets_the_count(client, person, settings):
    limit = settings.ANVIL["LOGIN_MAX_FAILURES"]
    for _ in range(limit - 1):
        sign_in(client, password="wrong-guess")
    assert sign_in(client).status_code == 302
    client.logout()
    for _ in range(limit - 1):
        sign_in(client, password="wrong-guess")
    assert sign_in(client).status_code == 302


def test_the_limit_can_be_turned_off(client, person, settings):
    settings.ANVIL = {**settings.ANVIL, "LOGIN_MAX_FAILURES": 0}
    for _ in range(20):
        sign_in(client, password="wrong-guess")
    assert sign_in(client).status_code == 302
