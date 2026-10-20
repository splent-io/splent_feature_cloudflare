"""Only administrators manage the captcha keys.

The settings screen only asked for a login, so any registered account could
read the Turnstile secret key and replace both keys, which switches the
captcha of every form on the site, and the sidebar offered the link to
everyone. The keys are site secrets, so staff are refused as well: only an
admin gets in, everyone else signed in gets 403 and an anonymous visitor is
sent to log in. Another feature can decide for this screen with an access
policy, and the sidebar link follows it.
"""

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository

STORED = {
    "turnstile_site_key": "site-key-of-the-site",
    "turnstile_secret_key": "secret-key-of-the-site",
}

# What a POST sends: a new pair of keys, which an admin's request stores.
FORM = {"site_key": "site-key-from-the-form", "secret_key": "secret-key-from-the-form"}


def _stored_keys():
    settings = service_proxy("SettingsService")
    return {key: settings.get(key) for key in STORED}


def _keys_saved():
    return _stored_keys() == {
        "turnstile_site_key": FORM["site_key"],
        "turnstile_secret_key": FORM["secret_key"],
    }


# Every admin route of the feature, what an admin gets back and, for a POST,
# what it must have changed. test_every_route_is_classified keeps the list
# complete, so a new route cannot skip these checks.
ADMIN_ENDPOINTS = [
    ("GET", "/admin/captcha", 200, None),
    ("POST", "/admin/captcha", 302, _keys_saved),
]

# Every other rule the feature serves, open to everyone. There is none: the
# feature ships no assets, and its check runs inside the other features'
# form routes through their signals.
PUBLIC_ENDPOINTS = []


def _ids(endpoint):
    method, rule, *_ = endpoint
    return f"{method} {rule}"


def _account(test_client, email, role):
    with test_client.application.app_context():
        user = UserRepository().create(
            email=email, password="analytical", active=True, role=role
        )
        return user.id


def _sign_in_as(test_client, user_id):
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _sign_in(test_client, role):
    _sign_in_as(test_client, _account(test_client, f"{role}-captcha@example.com", role))


def _call(test_client, method, rule):
    with test_client.application.app_context():
        service_proxy("SettingsService").set_many(STORED)
    if method == "POST":
        return test_client.post(rule, data=FORM)
    return test_client.get(rule)


def _sidebar_link(test_client, user_id):
    from splent_io.splent_feature_cloudflare.hooks import cloudflare_admin_link

    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return cloudflare_admin_link()


@pytest.fixture
def access_policy(monkeypatch):
    """register_access_policy on an empty registry, put back after the test.

    The policies other features registered at startup come back untouched.
    """
    from splent_framework.decorators import decorators

    monkeypatch.setattr(decorators, "_policies", {})
    return register_access_policy


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, *_ = endpoint
    response = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]
    with test_client.application.app_context():
        assert _stored_keys() == STORED


@pytest.mark.parametrize("role", ["user", "staff"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_everyone_but_an_admin_is_refused(test_client, endpoint, role):
    method, rule, *_ = endpoint
    _sign_in(test_client, role)
    response = _call(test_client, method, rule)
    assert response.status_code == 403
    assert b"secret-key-of-the-site" not in response.data
    with test_client.application.app_context():
        assert _stored_keys() == STORED


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_an_admin_gets_in(test_client, endpoint):
    method, rule, expected, changed = endpoint
    _sign_in(test_client, "admin")
    response = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    if changed is not None:
        with test_client.application.app_context():
            assert changed()


def test_every_route_is_classified(test_app):
    """A new route of any kind fails here until it joins one of the two lists."""
    package = "splent_io.splent_feature_cloudflare"
    served = set()
    for rule in test_app.url_map.iter_rules():
        module = getattr(test_app.view_functions[rule.endpoint], "__module__", "")
        if (
            rule.endpoint.startswith("cloudflare.")
            or module == package
            or module.startswith(package + ".")
        ):
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                served.add((method, rule.rule))

    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    public = set(PUBLIC_ENDPOINTS)
    assert all(rule.startswith("/admin") for _, rule in gated)
    assert not any(rule.startswith("/admin") for _, rule in public)
    assert sorted(served - gated - public) == [], "classify these routes"
    assert sorted((gated | public) - served) == [], "these routes are gone"


@pytest.mark.parametrize(
    "role, shown", [("user", False), ("staff", False), ("admin", True)]
)
def test_the_sidebar_link_is_only_for_admins(test_client, role, shown):
    user_id = _account(test_client, f"sidebar-{role}-captcha@example.com", role)
    assert ("/admin/captcha" in _sidebar_link(test_client, user_id)) is shown


def test_an_access_policy_decides_for_the_screen_and_the_link(
    test_client, access_policy
):
    keeper_id = _account(test_client, "keeper-captcha@example.com", "staff")
    admin_id = _account(test_client, "admin-kept-out-captcha@example.com", "admin")

    def key_keepers(user, endpoint, view_args):
        if user.id == keeper_id:
            return True
        if user.id == admin_id:
            return False
        return None

    access_policy("cloudflare.admin", key_keepers)

    # A staff account the policy lets in opens the screen and sees the link.
    assert "/admin/captcha" in _sidebar_link(test_client, keeper_id)
    _sign_in_as(test_client, keeper_id)
    assert test_client.get("/admin/captcha").status_code == 200

    # An admin the policy refuses gets 403 and no link.
    assert _sidebar_link(test_client, admin_id) == ""
    _sign_in_as(test_client, admin_id)
    assert test_client.get("/admin/captcha").status_code == 403
