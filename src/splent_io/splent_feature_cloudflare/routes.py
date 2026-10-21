from flask import flash, redirect, render_template, request, url_for
from flask_babel import gettext as _

from splent_io.splent_feature_cloudflare import cloudflare_bp
from splent_io.splent_feature_cloudflare.services import CloudflareService
from splent_framework.decorators.decorators import role_required
from splent_framework.services.service_locator import service_proxy

# The captcha keys are site secrets, so only administrators manage them.
ADMIN_ROLES = ("admin",)


def _why_open(secret):
    """Why a secret leaves the forms open, or None when it does not.

    The answer is "empty" or "test-key", and the screen words its warning
    for each case.
    """
    if not CloudflareService.leaves_forms_open(secret):
        return None
    return "test-key" if secret else "empty"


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

    The screen warns while the secret in effect leaves the forms open,
    because it is empty or Cloudflare's always-pass test key, and says
    beside the remove box when the secret the box would hand the check back
    to does, so one click cannot quietly leave the forms unprotected. The
    keys are Turnstile's, so the check asks this feature's own service
    rather than whichever CaptchaService is current.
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
        open_in_effect=_why_open(turnstile.secret_key()),
        open_after_removal=_why_open(turnstile.configured_secret_key()),
    )
