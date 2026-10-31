"""The stored Turnstile secret never goes back to the browser.

The settings screen wrote the stored secret into the value of its input, so
anyone who saw the page, its source or a cached copy had the key. The field
now always comes back empty and the screen only says whether a secret is
stored. Submitting it empty keeps the stored secret, a new value replaces
it, and the remove box clears it, which hands the check back to the
product's TURNSTILE_SECRET_KEY. The site key is public and stays visible.

That key defaults to Cloudflare's always-pass test key, so one click on the
remove box could leave the forms unprotected while a real site key stayed
stored. The screen now warns while the test key is the secret in effect,
and says beside the remove box when it is the one the box would hand back.

An empty secret leaves the forms just as open, because the check then lets
every submission through, but only the test key was warned about. The
screen now warns for an empty secret too, with its own message, in both
places.
"""

from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_cloudflare.services import TEST_SECRET_KEY

# The marks of the warnings, stable whatever language the screen speaks.
# Each one names the case, the test key or no secret at all.
IN_EFFECT = 'data-secret-warning="test-key"'
HANDS_BACK = 'data-remove-hands-back="test-key"'
NONE_IN_EFFECT = 'data-secret-warning="empty"'
NONE_HANDED_BACK = 'data-remove-hands-back="empty"'

# Any warning at all, whichever case it names.
ANY_IN_EFFECT = "data-secret-warning="
ANY_HANDED_BACK = "data-remove-hands-back="

SITE_KEY = "site-key-of-the-site"
SECRET_KEY = "secret-key-of-the-site"


def _as_admin(test_client):
    with test_client.application.app_context():
        user = UserRepository().create(
            email="admin-secret@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        user_id = user.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _store(test_client, **keys):
    with test_client.application.app_context():
        service_proxy("SettingsService").set_many(keys)


def _stored(test_client, key):
    with test_client.application.app_context():
        return service_proxy("SettingsService").get(key)


def _save(test_client, **form):
    response = test_client.post("/admin/captcha", data=form)
    assert response.status_code == 302
    return response


def test_the_secret_never_appears_in_the_page(test_client):
    _as_admin(test_client)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    html = test_client.get("/admin/captcha").get_data(as_text=True)
    assert SECRET_KEY not in html
    assert 'data-secret-state="stored"' in html
    assert 'name="remove_secret_key"' in html
    # The site key is public, so it is still there to edit.
    assert SITE_KEY in html


def test_without_a_stored_secret_the_page_says_so(test_client):
    _as_admin(test_client)
    html = test_client.get("/admin/captcha").get_data(as_text=True)
    assert 'data-secret-state="none"' in html
    assert 'name="remove_secret_key"' not in html


def test_an_empty_submit_keeps_the_stored_secret(test_client):
    _as_admin(test_client)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    _save(test_client, site_key="another-site-key", secret_key="")
    assert _stored(test_client, "turnstile_secret_key") == SECRET_KEY
    assert _stored(test_client, "turnstile_site_key") == "another-site-key"


def test_a_new_value_replaces_the_stored_secret(test_client):
    _as_admin(test_client)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    _save(test_client, site_key=SITE_KEY, secret_key="a-new-secret")
    assert _stored(test_client, "turnstile_secret_key") == "a-new-secret"


def test_the_remove_box_clears_the_stored_secret(test_client):
    _as_admin(test_client)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    _save(test_client, site_key=SITE_KEY, secret_key="", remove_secret_key="1")
    assert _stored(test_client, "turnstile_secret_key") is None
    with test_client.application.app_context():
        # The product's configured secret answers again, or Cloudflare's
        # test secret while the product gives none.
        assert service_proxy("CaptchaService").secret_key() == (
            test_client.application.config.get("TURNSTILE_SECRET_KEY")
            or TEST_SECRET_KEY
        )


def test_a_new_value_wins_over_the_remove_box(test_client):
    _as_admin(test_client)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    _save(
        test_client, site_key=SITE_KEY, secret_key="a-new-secret", remove_secret_key="1"
    )
    assert _stored(test_client, "turnstile_secret_key") == "a-new-secret"


def _configure(test_client, monkeypatch, secret):
    """The product's TURNSTILE_SECRET_KEY, used when none is stored."""
    monkeypatch.setitem(test_client.application.config, "TURNSTILE_SECRET_KEY", secret)


def _screen(test_client):
    return test_client.get("/admin/captcha").get_data(as_text=True)


def test_the_screen_warns_while_the_test_secret_is_in_effect(test_client, monkeypatch):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, TEST_SECRET_KEY)
    html = _screen(test_client)
    assert IN_EFFECT in html
    assert NONE_IN_EFFECT not in html
    # Nothing is stored, so there is no remove box to warn beside.
    assert ANY_HANDED_BACK not in html


def test_without_a_configured_secret_the_test_secret_is_in_effect(
    test_client, monkeypatch
):
    """TURNSTILE_SECRET_KEY has no default; empty, Cloudflare's test secret
    answers, and the screen warns about it."""
    _as_admin(test_client)
    _configure(test_client, monkeypatch, "")
    html = _screen(test_client)
    assert IN_EFFECT in html
    assert NONE_IN_EFFECT not in html
    # Nothing is stored, so there is no remove box to warn beside.
    assert ANY_HANDED_BACK not in html


def test_a_real_stored_secret_over_no_configured_one_says_what_the_box_hands_back(
    test_client, monkeypatch
):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, "")
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    html = _screen(test_client)
    assert ANY_IN_EFFECT not in html
    # Removing it hands the check to Cloudflare's test secret.
    assert HANDS_BACK in html
    assert NONE_HANDED_BACK not in html


def test_the_screen_warns_when_the_test_secret_is_the_one_stored(
    test_client, monkeypatch
):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, "a-real-configured-secret")
    _store(
        test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=TEST_SECRET_KEY
    )
    assert IN_EFFECT in _screen(test_client)


def test_a_real_stored_secret_over_the_test_one_says_what_the_box_hands_back(
    test_client, monkeypatch
):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, TEST_SECRET_KEY)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    html = _screen(test_client)
    assert ANY_IN_EFFECT not in html
    assert HANDS_BACK in html
    assert NONE_HANDED_BACK not in html


def test_no_warning_with_a_real_configured_secret(test_client, monkeypatch):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, "a-real-configured-secret")
    html = _screen(test_client)
    assert ANY_IN_EFFECT not in html
    assert ANY_HANDED_BACK not in html
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    html = _screen(test_client)
    assert ANY_IN_EFFECT not in html
    assert ANY_HANDED_BACK not in html


def test_removing_the_secret_onto_the_test_key_warns_on_the_next_screen(
    test_client, monkeypatch
):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, TEST_SECRET_KEY)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    response = test_client.post(
        "/admin/captcha",
        data={"site_key": SITE_KEY, "secret_key": "", "remove_secret_key": "1"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert IN_EFFECT in response.get_data(as_text=True)


def test_removing_the_secret_onto_no_configured_one_warns_on_the_next_screen(
    test_client, monkeypatch
):
    _as_admin(test_client)
    _configure(test_client, monkeypatch, "")
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    response = test_client.post(
        "/admin/captcha",
        data={"site_key": SITE_KEY, "secret_key": "", "remove_secret_key": "1"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert IN_EFFECT in response.get_data(as_text=True)
