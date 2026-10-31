import requests
from flask import current_app
from markupsafe import Markup

from splent_framework.assets.feature_assets import mark_painted
from splent_framework.managers.security_headers_manager import csp_nonce
from splent_framework.services.service_locator import service_proxy
from splent_io.splent_feature_captcha import CaptchaService

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

#: Cloudflare's documented test secret, the pair of the test site key
#: TURNSTILE_SITE_KEY defaults to. Used while neither the panel nor the
#: deployment gives a secret, so development works; never right for a live
#: site (leaves_forms_open).
TEST_SECRET_KEY = "1x0000000000000000000000000000000AA"

#: What Turnstile loads, for the page's Content-Security-Policy (csp.ask in
#: init_feature; the product approves it in [tool.splent.csp]).
CSP_SOURCES = {
    "script-src": ["https://challenges.cloudflare.com"],
    "frame-src": ["https://challenges.cloudflare.com"],
}


class CloudflareService(CaptchaService):
    """Cloudflare Turnstile, a CAPTCHA that protects forms from spam.

    A utility service with no DB model. It implements captcha's
    CaptchaService and registers through captcha, which draws the widget on
    the forms it protects and asks ``verify(token, remoteip)`` for their
    answers, as it does with recaptcha and captcha_image.

    Keys are read from the admin-editable SettingsService first (so they can be
    changed at runtime from the admin panel), falling back to the product's
    config/.env (TURNSTILE_SITE_KEY / TURNSTILE_SECRET_KEY).
    """

    # Where the Turnstile widget posts its token.
    field_name = "cf-turnstile-response"

    def _setting(self, key):
        """Read an admin-editable setting, tolerating an absent SettingsService."""
        try:
            return service_proxy("SettingsService").get(key, None)
        except Exception:
            return None

    def site_key(self):
        return self._setting("turnstile_site_key") or current_app.config.get(
            "TURNSTILE_SITE_KEY", ""
        )

    def configured_secret_key(self):
        """The product's TURNSTILE_SECRET_KEY, used when none is stored, and
        Cloudflare's test secret while the product gives none."""
        return current_app.config.get("TURNSTILE_SECRET_KEY") or TEST_SECRET_KEY

    def secret_key(self):
        return self._setting("turnstile_secret_key") or self.configured_secret_key()

    @staticmethod
    def leaves_forms_open(secret):
        """Whether a secret lets every submission through.

        verify() passes everything while the secret is empty. Cloudflare's
        test secret accepts only Cloudflare's public dummy token, which any
        bot can send, and refuses the real tokens a real site key produces,
        so with it the forms keep bots out no better than with no captcha
        and may refuse real visitors. Right for development, never for a
        live site.
        """
        return not secret or secret == TEST_SECRET_KEY

    def enabled(self):
        return bool(self.site_key())

    def widget(self):
        """The Turnstile widget markup to drop inside a form."""
        key = self.site_key()
        if not key:
            return Markup("")
        return Markup('<div class="cf-turnstile" data-sitekey="{}"></div>').format(key)

    def script_tag(self):
        """The Turnstile JS, to include once on a page that renders the widget."""
        if not self.enabled():
            return Markup("")
        # captcha draws it in the form's page: the page gets the sources.
        mark_painted("cloudflare")
        return Markup(
            '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js"'
            ' nonce="{}" async defer></script>'
        ).format(csp_nonce())

    def verify(self, token, remoteip=None):
        """Validate a Turnstile token with Cloudflare. Returns True/False.

        If no secret is in effect, returns True and blocks nothing, one of
        the two cases leaves_forms_open() reports.
        """
        secret = self.secret_key()
        if not secret:
            return True
        if not token:
            return False
        try:
            data = {"secret": secret, "response": token}
            if remoteip:
                data["remoteip"] = remoteip
            resp = requests.post(VERIFY_URL, data=data, timeout=10)
            return bool(resp.json().get("success"))
        except Exception:
            return False
