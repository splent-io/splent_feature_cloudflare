from flask import flash, redirect, render_template, request, url_for
from flask_babel import gettext as _

from splent_io.splent_feature_cloudflare import cloudflare_bp
from splent_io.splent_feature_cloudflare.config import TEST_SECRET_KEY
from splent_io.splent_feature_cloudflare.services import CloudflareService
from splent_framework.decorators.decorators import role_required
from splent_framework.services.service_locator import service_proxy

# The captcha keys are site secrets, so only administrators manage them.
ADMIN_ROLES = ("admin",)


# =====================================================================
# ADMIN screen for the captcha (Cloudflare Turnstile) keys
# =====================================================================
@cloudflare_bp.route("/admin/captcha", methods=["GET", "POST"])
@role_required(*ADMIN_ROLES)
def admin_settings():
    """Edit the Turnstile keys from the admin (runtime, no .env edit needed).

    The stored secret never goes back to the browser, so its field always
    comes back empty. Submitting it empty keeps the stored secret, a value
    replaces it, and only the remove box clears it, which hands the check
    back to the product's TURNSTILE_SECRET_KEY. The site key is public and
    is saved as sent.

    The screen warns while the secret in effect is Cloudflare's always-pass
    test key, and says beside the remove box when that key is the one the
    box would hand the check back to, so one click cannot quietly leave the
    forms unprotected. The keys are Turnstile's, so the check asks this
    feature's own service rather than whichever CaptchaService is current.
    """
    settings = service_proxy("SettingsService")
    if request.method == "POST":
        values = {"turnstile_site_key": (request.form.get("site_key") or "").strip()}
        secret_key = (request.form.get("secret_key") or "").strip()
        if secret_key:
            values["turnstile_secret_key"] = secret_key
        elif request.form.get("remove_secret_key"):
            values["turnstile_secret_key"] = ""
        settings.set_many(values)
        flash(_("Captcha settings saved."), "success")
        return redirect(url_for("cloudflare.admin_settings"))
    turnstile = CloudflareService()
    return render_template(
        "cloudflare/admin/settings.html",
        secret_stored=bool(settings.get("turnstile_secret_key")),
        test_secret_in_use=turnstile.uses_test_secret(),
        test_secret_configured=turnstile.configured_secret_key() == TEST_SECRET_KEY,
    )
