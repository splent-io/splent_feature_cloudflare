"""Only administrators manage the captcha keys.

The settings screen only asked for a login, so any registered account could
read the Turnstile secret key and replace both keys, which switches the
captcha of every form on the site, and the sidebar offered the link to
everyone. The keys are site secrets, so staff are refused as well. Only an
admin gets in, everyone else signed in gets 403 and an anonymous visitor is
sent to log in. Another feature can decide for this screen with an access
policy, and the sidebar link follows it.

Every test here runs without the access policies other features register at
startup, so the product's own policies cannot open or close this screen
behind the test's back. They come back when each test ends.
"""

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository

pytestmark = pytest.mark.usefixtures("no_access_policies")

PACKAGE = "splent_io.splent_feature_cloudflare"

STORED = {
    "turnstile_site_key": "site-key-of-the-site",
    "turnstile_secret_key": "secret-key-of-the-site",
}

# What a POST sends, a new pair of keys, which an admin's request stores.
FORM = {"site_key": "site-key-from-the-form", "secret_key": "secret-key-from-the-form"}


def _stored_keys():
    settings = service_proxy("SettingsService")
    return {key: settings.get(key) for key in STORED}


def _untouched():
    """The stored keys are the ones the site had."""
    return _stored_keys() == STORED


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

# Every other rule the feature serves, open to everyone, what a visitor
# without an account gets back and, for a POST, what it must have done.
# There is none. The feature ships no assets, and its check runs inside the
# other features' form routes through their signals.
PUBLIC_ENDPOINTS = []


def _ids(endpoint):
    method, rule, *_ = endpoint
    return f"{method} {rule}"


def _served(app):
    """The rules this feature's own views serve, by the module defining them.

    A refiner adds routes to this blueprint through extends.routes from its
    own package, so its routes do not belong to this feature and are not
    classified here.
    """
    served = set()
    for rule in app.url_map.iter_rules():
        module = getattr(app.view_functions[rule.endpoint], "__module__", "") or ""
        if module == PACKAGE or module.startswith(PACKAGE + "."):
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                served.add((method, rule.rule))
    return served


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


def _public_call(test_client, method, rule):
    return test_client.open(rule, method=method)


def _sidebar_link(test_client, user_id):
    from splent_io.splent_feature_cloudflare.hooks import cloudflare_admin_link

    with test_client.application.test_request_context():
        login_user(db.session.get(User, user_id))
        return cloudflare_admin_link()


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_anonymous_is_sent_to_log_in(test_client, endpoint):
    method, rule, *_ = endpoint
    response = _call(test_client, method, rule)
    assert response.status_code == 302
    assert "login" in response.headers["Location"]
    with test_client.application.app_context():
        assert _untouched()


@pytest.mark.parametrize("role", ["user", "staff"])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_everyone_but_an_admin_is_refused(test_client, endpoint, role):
    method, rule, *_ = endpoint
    _sign_in(test_client, role)
    response = _call(test_client, method, rule)
    assert response.status_code == 403
    assert b"secret-key-of-the-site" not in response.data
    with test_client.application.app_context():
        assert _untouched()


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=_ids)
def test_an_admin_gets_in(test_client, endpoint):
    method, rule, expected, changed = endpoint
    _sign_in(test_client, "admin")
    response = _call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    with test_client.application.app_context():
        if changed is None:
            # A GET only reads.
            assert _untouched()
        else:
            assert changed()


@pytest.mark.parametrize("endpoint", PUBLIC_ENDPOINTS, ids=_ids)
def test_a_public_route_opens_without_an_account(test_client, endpoint):
    method, rule, expected, done = endpoint
    response = _public_call(test_client, method, rule)
    assert response.status_code == expected
    if expected == 302:
        assert "login" not in response.headers["Location"]
    if done is not None:
        with test_client.application.app_context():
            assert done(response)


def test_every_route_is_classified(test_app):
    """A new route of any kind fails here until it joins one of the two lists."""
    served = _served(test_app)
    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    public = {(method, rule) for method, rule, *_ in PUBLIC_ENDPOINTS}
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
    test_client, no_access_policies
):
    keeper_id = _account(test_client, "keeper-captcha@example.com", "user")
    admin_id = _account(test_client, "admin-kept-out-captcha@example.com", "admin")

    def key_keepers(user, endpoint, view_args):
        if user.id == keeper_id:
            return True
        if user.id == admin_id:
            return False
        return None

    # Registered inside no_access_policies, so it goes when the test ends and
    # the policies other features registered at startup come back.
    register_access_policy("cloudflare.admin", key_keepers)

    # A plain account the policy lets in sees the link and opens the screen.
    assert "/admin/captcha" in _sidebar_link(test_client, keeper_id)
    _sign_in_as(test_client, keeper_id)
    assert test_client.get("/admin/captcha").status_code == 200

    # An admin, the role this screen asks for, gets no link and 403 when the
    # policy refuses it.
    assert _sidebar_link(test_client, admin_id) == ""
    _sign_in_as(test_client, admin_id)
    assert test_client.get("/admin/captcha").status_code == 403
