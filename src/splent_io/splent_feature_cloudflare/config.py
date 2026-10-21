"""Cloudflare Turnstile configuration (a privacy-friendly anti-spam CAPTCHA).

Set TURNSTILE_SITE_KEY / TURNSTILE_SECRET_KEY in the product's .env (dev/prod).
The defaults are Cloudflare's official TEST keys, so development works out of
the box. A live site sets its real keys, because the test secret, like an
empty one, does not protect its forms. The settings screen warns while
either is in effect.
"""

import os

# Cloudflare's documented test keys: they always pass, safe for dev only.
TEST_SITE_KEY = "1x00000000000000000000AA"
TEST_SECRET_KEY = "1x0000000000000000000000000000000AA"


def inject_config(app):
    app.config.update(
        {
            "TURNSTILE_SITE_KEY": os.getenv("TURNSTILE_SITE_KEY", TEST_SITE_KEY),
            "TURNSTILE_SECRET_KEY": os.getenv("TURNSTILE_SECRET_KEY", TEST_SECRET_KEY),
        }
    )
