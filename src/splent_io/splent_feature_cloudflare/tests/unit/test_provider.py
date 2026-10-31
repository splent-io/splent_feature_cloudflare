"""cloudflare is a provider of captcha.

It used to register CaptchaService, connect its own checks to the comment,
contact and careers forms and give templates their helpers, all on its own.
Now it implements captcha's interface and registers through captcha, which
does the rest once for every provider.
"""

import importlib

import pytest
from flask import Flask

from splent_framework.services.service_locator import get_service_class
from splent_io.splent_feature_captcha.services import CaptchaService
from splent_io.splent_feature_cloudflare import init_feature, inject_context_vars
from splent_io.splent_feature_cloudflare.services import (
    TEST_SECRET_KEY,
    CloudflareService,
)

SITE_KEY = "a-site-key"


@pytest.fixture
def app(monkeypatch):
    # No SettingsService: the keys come from the config alone.
    monkeypatch.setattr(CloudflareService, "_setting", lambda self, key: None)
    app = Flask(__name__)
    app.config.update(TURNSTILE_SITE_KEY=SITE_KEY, TURNSTILE_SECRET_KEY="a-secret")
    with app.test_request_context():
        yield app


def test_it_implements_captchas_interface():
    assert issubclass(CloudflareService, CaptchaService)


def test_it_registers_as_the_captcha_service(app):
    init_feature(app)

    assert get_service_class(app, "CaptchaService") is CloudflareService


def test_it_leaves_the_template_helpers_to_captcha(app):
    assert inject_context_vars(app) == {}


def test_it_connects_no_check_of_its_own():
    """captcha connects one check per form, for every provider."""
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("splent_io.splent_feature_cloudflare.signals")


def test_the_answer_is_the_token_turnstile_posts(app):
    form = {"cf-turnstile-response": "a-token", "captcha": "other"}

    assert CloudflareService().token_from(form) == "a-token"


def test_the_widget_carries_the_site_key(app):
    assert f'data-sitekey="{SITE_KEY}"' in str(CloudflareService().widget())


def test_the_script_is_cloudflares(app):
    script = str(CloudflareService().script_tag())

    assert "challenges.cloudflare.com/turnstile" in script


def test_without_a_site_key_nothing_is_drawn(app):
    app.config["TURNSTILE_SITE_KEY"] = ""

    assert str(CloudflareService().widget()) == ""
    assert str(CloudflareService().script_tag()) == ""


def test_without_a_secret_cloudflares_test_secret_is_used(app):
    """The secret has no default in a committed file; development still
    works on Cloudflare's public test pair."""
    app.config["TURNSTILE_SECRET_KEY"] = ""

    assert CloudflareService().secret_key() == TEST_SECRET_KEY


def test_without_a_token_the_answer_is_refused(app):
    assert CloudflareService().verify(None) is False


def test_the_script_carries_the_pages_nonce(app):
    """A Content-Security-Policy that is enforced runs it only with it."""
    from splent_framework.managers.security_headers_manager import csp_nonce

    with app.test_request_context():
        assert f'nonce="{csp_nonce()}"' in str(CloudflareService().script_tag())


def test_it_asks_the_policy_for_what_its_widget_loads(app):
    from splent_framework.managers import csp

    csp.clear_asked()
    init_feature(app)
    asked = csp.asked_by("cloudflare", app)
    csp.clear_asked()
    assert "https://challenges.cloudflare.com" in asked["script-src"]
    assert "https://challenges.cloudflare.com" in asked["frame-src"]
