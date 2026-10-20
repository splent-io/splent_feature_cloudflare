# splent_feature_cloudflare

The `cloudflare` feature of a [SPLENT](https://splent.io) product line.

A SPLENT feature is a Python package that a product composes with others.
Its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## What it does

Cloudflare Turnstile as the product's captcha. It registers the generic
`CaptchaService`, gives templates `captcha_script()` and `captcha_widget()`,
and vetoes the comment, contact and careers submissions whose token does not
verify. The keys come from the settings stored by the panel first and from
`TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY` second. Their defaults are
Cloudflare's test keys, which always pass, so development works out of the
box.

The panel edits the keys at `/admin/captcha`.

## Access

`/admin/captcha` opens only for the accounts whose role is `admin`. The
keys are site secrets and switch the captcha of every form, so staff are
refused too. Any other signed-in account gets 403 and does not see the
Captcha link in the sidebar, and an anonymous visitor is sent to log in.

A product cannot change this. There is no setting for it, and a refinement
cannot loosen it either, because it may add routes to this feature but never
replace one of its own. To let a person manage the keys, give their account
the admin role.

```bash
splent feature:auth set-role someone@example.com admin
```

## Use it in a product

```bash
splent feature:add splent_feature_cloudflare
```

## Develop

```bash
splent feature:test splent_feature_cloudflare
splent feature:contract splent_feature_cloudflare
```

## Release

```bash
splent feature:release splent_feature_cloudflare --dry-run --bump patch
splent feature:release splent_feature_cloudflare
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
