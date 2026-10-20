"""Only administrators manage the captcha keys.

The settings screen only asked for a login, so any registered account could
read the Turnstile secret key and replace both keys, which switches the
captcha of every form on the site, and the sidebar offered the link to
everyone. The keys are site secrets, so staff are refused as well: only an
admin gets in, everyone else signed in gets 403 and an anonymous visitor is
sent to log in.
"""

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository

# Every admin route of the feature and what an admin gets back.
# test_every_admin_route_is_listed keeps the list complete, so a new route
# cannot skip these checks.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/captcha", 200),
    ("POST", "/admin/captcha", 302),
]

STORED = {
    "turnstile_site_key": "site-key-of-the-site",
    "turnstile_secret_key": "secret-key-of-the-site",
}

# What a POST sends: blank keys, which hand the captcha back to the
# product's configuration, so the admin case leaves nothing behind.
FORM = {"site_key": "", "secret_key": ""}


def _ids(endpoint):
    method, rule, _ = endpoint
    return f"{method} {rule}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in(test_client, role):
    user_id = _account(test_client, f"{role}-captcha@example.com", role)
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _stored_keys(test_client):
    with test_client.application.app_context():
        settings = service_proxy("SettingsService")
        return {key: settings.get(key) for key in STORED}


def _call(test_client, method, rule):
    with test_client.application.app_context():
        service_proxy("SettingsService").set_many(STORED)
    if method == "POST":
        return test_client.post(rule, data=FORM)
    return test_client.get(rule)


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, _ = endpoint
    response = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]


@pytest.mark.parametrize("role", ["user", "staff"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_everyone_but_an_admin_is_refused(test_client, endpoint, role):
    method, rule, _ = endpoint
    _sign_in(test_client, role)
    response = _call(test_client, method, rule)
    assert response.status_code == 403
    assert b"secret-key-of-the-site" not in response.data
    assert _stored_keys(test_client) == STORED


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_an_admin_gets_in(test_client, endpoint):
    method, rule, expected = endpoint
    _sign_in(test_client, "admin")
    response = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]


def test_every_admin_route_is_listed(test_app):
    served = {
        (method, rule.rule)
        for rule in test_app.url_map.iter_rules()
        if rule.endpoint.startswith("cloudflare.") and rule.rule.startswith("/admin")
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }
    assert served == {(method, rule) for method, rule, _ in ADMIN_ENDPOINTS}


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", False), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_admins(test_client, role, shown):
    from splent_io.splent_feature_cloudflare.hooks import cloudflare_admin_link

    user_id = _account(test_client, f"sidebar-{role}-captcha@example.com", role)
    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        assert ("/admin/captcha" in cloudflare_admin_link()) is shown
