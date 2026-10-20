from flask import request, url_for

from splent_framework.decorators.decorators import has_role
from splent_framework.hooks.template_hooks import register_template_hook
from splent_io.splent_feature_cloudflare.routes import ADMIN_ROLES


def cloudflare_admin_link():
    """Sidebar entry for the Captcha (Cloudflare Turnstile) settings screen.

    Drawn for the accounts the screen lets in. Asking with the endpoint the
    link opens makes it follow an access policy another feature registers.
    """
    if not has_role(*ADMIN_ROLES, endpoint="cloudflare.admin_settings"):
        return ""
    active = (
        "active"
        if request.endpoint and request.endpoint.startswith("cloudflare.admin")
        else ""
    )
    return (
        f'<li class="sidebar-item {active}">'
        f'<a class="sidebar-link" href="{url_for("cloudflare.admin_settings")}">'
        '<i class="align-middle" data-feather="shield"></i> '
        '<span class="align-middle">Captcha</span>'
        "</a>"
        "</li>"
    )


register_template_hook("layout.authenticated_sidebar", cloudflare_admin_link)
