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

## Local check on a development laptop

You can test the complete login flow without installing Home Assistant. In
PowerShell, from the repository directory, run:

```powershell
.\tools\local_check.ps1
```

This launcher finds the bundled Codex Python automatically, creates `.venv`,
installs the local dependency, and starts the checker. If PowerShell blocks
local scripts, run this process-scoped command once in the same terminal:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

To watch an automatically guided login in a real Microsoft Edge window, use:

```powershell
.\tools\local_check.ps1 -Browser
```

The checker rejects the cookie banner, fills and submits the email address and
password, detects the visible 2FA field, asks for the code, submits it in the
same browser session, and navigates to the usage URL. Edge stays visible during
the whole process. If Odido changes a field, you can take over manually in that
same window.

The Edge profile is stored under `debug/browser-profile`. Because Odido can use
cookies that browsers normally delete on exit, the checker also exports its
Playwright storage state to `debug/odido-storage-state.json` and restores it
before the next dashboard request. Git ignores all of `debug/`. Treat these
local files as secrets: anyone who obtains them may be able to access your
Odido session. If Odido still accepts the restored session, email, password,
and 2FA are skipped. You only need to sign in again after Odido expires or
revokes the session.

When manual browser interaction is needed, the checker detects completion
automatically; you do not need to switch back to PowerShell and press Enter.
After showing the result, Edge closes automatically after a short preview.

Pass the exact page on which you previously saw the mobile usage:

```powershell
.\tools\local_check.ps1 -Browser -UsageUrl "https://www.odido.nl/my/..."
```

The checker shows the email address, password, and confirmation code while you
type them, which is useful during local development. Make sure nobody can see
your terminal or screen. A successful check prints the recognized usage as
JSON. Credentials, codes, and cookies are never written to disk or logs.

If login succeeds but usage is not recognized, first find the exact usage page
in Mijn Odido and pass its address:

```powershell
.\tools\local_check.ps1 -UsageUrl "https://www.odido.nl/my/..."
```

For local troubleshooting only, `-SaveHtml` saves the authenticated response
under `debug/`, which Git ignores. That file can contain phone numbers, account
details, and other personal data; do not share it without redacting it.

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
