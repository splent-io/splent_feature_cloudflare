"""Cloudflare Turnstile configuration (a privacy-friendly anti-spam CAPTCHA).

[tool.splent.config_schema] in pyproject.toml declares TURNSTILE_SITE_KEY
and TURNSTILE_SECRET_KEY, the secret as a secret, and the framework resolves
them into app.config, typed, right after inject_config. The site key
defaults to Cloudflare's public test key, and an empty secret falls back to
Cloudflare's public test secret in services.py, so development works out of
the box. A live site sets its real keys, because the test secret does not
protect its forms; the settings screen warns while it is in effect.
"""


def inject_config(app):
    """Nothing to derive: the framework resolves every declared key."""
