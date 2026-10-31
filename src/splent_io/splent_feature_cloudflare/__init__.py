from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.managers import csp

from splent_io.splent_feature_captcha import register_captcha_provider
from splent_io.splent_feature_cloudflare.services import (
    CSP_SOURCES,
    CloudflareService,
)

cloudflare_bp = create_blueprint(__name__)


def init_feature(app):
    # The Cloudflare Turnstile provider of captcha, next to recaptcha and
    # captcha_image. captcha draws its widget on the forms it protects
    # (CAPTCHA_PROTECTED_FORMS) and asks it to verify their answers.
    register_captcha_provider(app, CloudflareService)
    csp.ask("cloudflare", CSP_SOURCES)


def inject_context_vars(app):
    # captcha_widget() and captcha_script() are captcha's, the same for
    # every provider.
    return {}
