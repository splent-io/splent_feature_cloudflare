"""Which Turnstile secrets leave the forms open.

The settings screen warned only while the secret in effect was Cloudflare's
test key, but verify() passes every submission while the secret is empty
too, so an empty secret left the forms just as open without a word.
CloudflareService.leaves_forms_open is the one check the screen asks, true
for an empty secret and for the test key, false for a real one.
"""

import pytest

from splent_io.splent_feature_cloudflare.services import TEST_SECRET_KEY
from splent_io.splent_feature_cloudflare.services import CloudflareService


@pytest.mark.parametrize(
    "secret, is_open",
    [
        ("", True),
        (None, True),
        (TEST_SECRET_KEY, True),
        ("a-real-secret-key", False),
    ],
    ids=["empty", "none", "test key", "real key"],
)
def test_which_secrets_leave_the_forms_open(secret, is_open):
    assert CloudflareService.leaves_forms_open(secret) is is_open


def test_an_empty_secret_lets_every_submission_through(monkeypatch):
    """The empty case is what verify() does, not only what the check says."""
    monkeypatch.setattr(CloudflareService, "secret_key", lambda self: "")
    assert CloudflareService.leaves_forms_open(CloudflareService().secret_key())
    # No token at all, and no request to Cloudflare, still passes.
    assert CloudflareService().verify(None) is True
