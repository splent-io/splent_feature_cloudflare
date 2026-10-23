"""Turnstile on the forms captcha protects.

captcha draws cloudflare's widget and script in the sign-up's slot and asks
it to verify the token on submit. Cloudflare is never called here: a test
that needs a verdict gives one.
"""

import pytest

from splent_framework.services.service_locator import get_service_class
from splent_io.splent_feature_cloudflare.services import CloudflareService


@pytest.fixture
def signup_protected(test_app, monkeypatch):
    if "signup" not in test_app.blueprints:
        pytest.skip("the product does not install signup")
    monkeypatch.setitem(test_app.config, "CAPTCHA_PROTECTED_FORMS", ["signup"])


def test_it_is_the_products_captcha(test_app):
    assert get_service_class(test_app, "CaptchaService") is CloudflareService


def test_the_sign_up_draws_the_turnstile_widget_and_script(
    test_client, signup_protected
):
    html = test_client.get("/signup/").get_data(as_text=True)

    assert "challenges.cloudflare.com/turnstile/v0/api.js" in html
    assert 'class="cf-turnstile"' in html
    assert html.index('class="cf-turnstile"') < html.index('name="submit"')


def test_a_sign_up_left_out_draws_nothing_of_cloudflare(
    test_client, test_app, monkeypatch, signup_protected
):
    monkeypatch.setitem(test_app.config, "CAPTCHA_PROTECTED_FORMS", ["contact"])

    html = test_client.get("/signup/").get_data(as_text=True)

    assert "cf-turnstile" not in html
    assert "challenges.cloudflare.com" not in html


def test_the_check_asks_cloudflare_for_the_posted_token(
    test_client, monkeypatch, signup_protected
):
    from splent_io.splent_feature_captcha.signals import check_signup

    asked = []
    monkeypatch.setattr(
        CloudflareService,
        "verify",
        lambda self, token, remoteip=None: asked.append(token) or False,
    )

    with test_client.application.test_request_context():
        verdict = check_signup(None, form={"cf-turnstile-response": "a-token"})

    assert verdict is False
    assert asked == ["a-token"]
