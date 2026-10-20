"""The stored Turnstile secret never goes back to the browser.

The settings screen wrote the stored secret into the value of its input, so
anyone who saw the page, its source or a cached copy had the key. The field
now always comes back empty and the screen only says whether a secret is
stored. Submitting it empty keeps the stored secret, a new value replaces
it, and the remove box clears it, which hands the check back to the
product's TURNSTILE_SECRET_KEY. The site key is public and stays visible.
"""

from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_auth.repositories import UserRepository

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
        # The product's configured secret answers again.
        assert service_proxy("CaptchaService").secret_key() == (
            test_client.application.config.get("TURNSTILE_SECRET_KEY", "")
        )


def test_a_new_value_wins_over_the_remove_box(test_client):
    _as_admin(test_client)
    _store(test_client, turnstile_site_key=SITE_KEY, turnstile_secret_key=SECRET_KEY)
    _save(
        test_client, site_key=SITE_KEY, secret_key="a-new-secret", remove_secret_key="1"
    )
    assert _stored(test_client, "turnstile_secret_key") == "a-new-secret"
