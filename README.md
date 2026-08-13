# Odido Mobile Usage for Home Assistant

Experimental HACS custom integration that reads mobile/5G data usage from
Mijn Odido. It supports the username/password login form and Odido's second
verification step (email, SMS, or authenticator code).

> This project is not affiliated with or endorsed by Odido. Mijn Odido has no
> documented public consumer API, so website changes may require updates.

## Install for development

1. Copy `custom_components/odido_mobile_usage` into Home Assistant's
   `config/custom_components` directory.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and select
   **Odido Mobile Usage**.
4. Enter the Mijn Odido email address and password, then enter the code Odido
   sends you.

The integration creates sensors for used, remaining, and allowed data plus a
usage percentage. It polls every 30 minutes.

## Debugging the authenticated usage page

The login form was verified against the public Odido page, but the exact
authenticated usage payload still needs a real account to validate. Set:

```yaml
logger:
  logs:
    custom_components.odido_mobile_usage: debug
```

If setup reports `unexpected_response`, download diagnostics from the
integration page. Diagnostics omit the password, cookie values, verification
code, and raw page content. The optional **Usage page URL** field lets us test
the exact Mijn Odido page that shows your 5G subscription without a new build.

Never post a password, confirmation code, cookie value, or unredacted HTML in
an issue or chat.

## HACS

In HACS, add this repository as a custom repository with category
**Integration**, then download **Odido Mobile Usage** and restart Home
Assistant.
