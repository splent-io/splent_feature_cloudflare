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
from flask import Flask
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_cloudflare import cloudflare_bp

pytestmark = pytest.mark.usefixtures("no_access_policies")

PACKAGE = "splent_io.splent_feature_cloudflare"

# The start of every feature's package, a refiner's included.
FEATURE_PACKAGES = "splent_io.splent_feature_"

# The rule of the assets route the framework gives a blueprint whose
# feature has an assets folder. This feature has none today.
ASSETS_RULE = f"/{cloudflare_bp.name}/<subfolder>/<path:filename>"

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


def _ids(endpoint):
    method, rule, *_ = endpoint
    return f"{method} {rule}"


def _in_package(module):
    return module == PACKAGE or module.startswith(PACKAGE + ".")


def _served(app):
    """(method, rule) for every rule this feature serves.

    A rule counts when its endpoint is on this feature's blueprint or its
    view lives in this feature's package. The endpoint brings in the assets
    route, whose view is the framework's BaseBlueprint, and the module
    brings in any rule the feature adds to the app outside the blueprint.
    A view from another feature's package is left out even on this
    blueprint. A refiner adds it through extends.routes, and its own suite
    classifies it.
    """
    served = set()
    for rule in app.url_map.iter_rules():
        module = getattr(app.view_functions[rule.endpoint], "__module__", "") or ""
        ours = rule.endpoint.startswith(cloudflare_bp.name + ".") or _in_package(module)
        refined = module.startswith(FEATURE_PACKAGES) and not _in_package(module)
        if ours and not refined:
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


def test_every_route_is_classified(test_app):
    """A new admin route fails here until it joins ADMIN_ENDPOINTS."""
    served = _served(test_app)
    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    assert all(rule.startswith("/admin") for _, rule in gated)
    admin = {(method, rule) for method, rule in served if rule.startswith("/admin")}
    assert sorted(admin - gated) == [], "classify these routes"
    assert sorted(gated - served) == [], "these routes are gone"


def test_the_only_public_route_is_the_assets(test_app):
    """The feature serves no public route other than its assets.

    Its check runs inside the other features' form routes through their
    signals, so it has no public screen. A route outside ADMIN_ENDPOINTS
    fails here until serving it to everyone is a decision, with a test that
    it opens without an account.
    """
    gated = {(method, rule) for method, rule, *_ in ADMIN_ENDPOINTS}
    public = _served(test_app) - gated
    assert sorted(public - {("GET", ASSETS_RULE)}) == [], "a public route"


@pytest.mark.usefixtures("test_app")
def test_a_view_a_refiner_adds_is_left_to_its_own_suite():
    """A view from another feature's package on this blueprint is left out.

    The refiner's package starts as this one does, as a refiner's often
    does, so only this package and its modules count as the feature's own.
    The feature's views stay in.
    """
    app = Flask(__name__)
    app.register_blueprint(cloudflare_bp)

    def refined():
        return ""

    refined.__module__ = PACKAGE + "_refined.routes"
    app.add_url_rule("/captcha/refined", f"{cloudflare_bp.name}.refined", refined)
    served = _served(app)
    assert ("GET", "/captcha/refined") not in served
    assert ("GET", "/admin/captcha") in served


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
