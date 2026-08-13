"""Interactive local check for the Mijn Odido login and usage flow."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import re
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_USAGE_URL = "https://www.odido.nl/my"


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Test the Odido login and mobile-usage flow from this laptop."
    )
    parser.add_argument(
        "--usage-url",
        default=DEFAULT_USAGE_URL,
        help="Authenticated Mijn Odido page that displays mobile usage.",
    )
    parser.add_argument(
        "--save-html",
        nargs="?",
        type=Path,
        const=Path("debug/odido_usage.html"),
        help=(
            "Save the authenticated response for local inspection. WARNING: "
            "the file can contain personal data. Default: debug/odido_usage.html"
        ),
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Open a visible Edge window and complete the Odido login manually.",
    )
    return parser.parse_args()


def _show_result(args: argparse.Namespace, final_url: str, html: str) -> int:
    from custom_components.odido_mobile_usage.api import OdidoParseError, parse_usage

    if args.save_html is not None:
        output = args.save_html.resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(html, encoding="utf-8")
        print(f"Let op: privépagina lokaal opgeslagen in {output}")

    try:
        usage = parse_usage(html)
    except OdidoParseError:
        print("\nLogin gelukt, maar de verbruikswaarden zijn nog niet herkend.")
        print(f"Uiteindelijke URL: {final_url}")
        print(f"Ontvangen HTML: {len(html):,} tekens")
        if args.save_html is None:
            print(
                "Voer opnieuw uit met --save-html om de pagina uitsluitend "
                "lokaal te onderzoeken. Deel dat bestand niet onbewerkt."
            )
        return 3

    result: dict[str, Any] = usage.as_dict()
    print("\nGelukt: Odido-verbruik is opgehaald en herkend.")
    print(f"Uiteindelijke URL: {final_url}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


async def _wait_for_browser_login(page: Any, timeout_seconds: int = 300) -> bool:
    """Wait until manual login finishes without requiring terminal input."""
    print(
        "Wachten tot de login in Edge is afgerond "
        f"(maximaal {timeout_seconds // 60} minuten)..."
    )
    for _ in range(timeout_seconds * 2):
        if "/login" not in page.url.lower():
            print("Login in Edge automatisch gedetecteerd.")
            return True
        await page.wait_for_timeout(500)
    return False


async def _close_browser_after_preview(seconds: int = 5) -> None:
    """Allow a short visual check, then let the profile close cleanly."""
    print(f"Edge sluit automatisch over {seconds} seconden; de sessie wordt bewaard.")
    await asyncio.sleep(seconds)


async def _run_browser(args: argparse.Namespace) -> int:
    try:
        from playwright.async_api import async_playwright
    except ModuleNotFoundError:
        print(
            "Playwright ontbreekt. Voer eerst uit: "
            r".\.venv\Scripts\python -m pip install -r requirements-local.txt",
            file=sys.stderr,
        )
        return 2

    profile_dir = PROJECT_ROOT / "debug" / "browser-profile"
    storage_state_file = PROJECT_ROOT / "debug" / "odido-storage-state.json"
    profile_dir.mkdir(parents=True, exist_ok=True)
    print("Zichtbare browsercheck starten met lokaal bewaarde Odido-sessie...")
    print(f"Browserprofiel: {profile_dir}")

    async with async_playwright() as playwright:
        try:
            browser = await playwright.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                channel="msedge",
                headless=False,
            )
        except Exception as err:
            print(
                "Microsoft Edge kon niet worden gestart. Sluit een eventueel nog "
                "geopend checkervenster en probeer opnieuw. "
                f"geïnstalleerd. Technische melding: {err}",
                file=sys.stderr,
            )
            return 2

        page = browser.pages[0] if browser.pages else await browser.new_page()
        try:
            if storage_state_file.exists():
                try:
                    stored_state = json.loads(
                        storage_state_file.read_text(encoding="utf-8")
                    )
                    stored_cookies = stored_state.get("cookies", [])
                    if stored_cookies:
                        await browser.add_cookies(stored_cookies)
                        print(
                            f"{len(stored_cookies)} lokaal bewaarde sessiecookie(s) "
                            "hersteld."
                        )
                except Exception as err:
                    print(
                        "Opgeslagen browsersessie kon niet worden hersteld; "
                        f"er volgt een nieuwe login. Technische melding: {err}"
                    )

            print(f"Bestaande sessie controleren via: {args.usage_url}")
            await page.goto(args.usage_url, wait_until="domcontentloaded")

            password_field = page.locator(
                '[data-interaction-id="login-password"], input[type="password"]'
            ).first
            try:
                login_required = "/login" in page.url.lower() or await password_field.is_visible()
            except Exception:
                login_required = "/login" in page.url.lower()

            if not login_required:
                print("Bestaande Odido-sessie is geldig; login en 2FA overgeslagen.")
                try:
                    await page.wait_for_load_state("networkidle", timeout=10_000)
                except Exception:
                    pass
                result = _show_result(args, page.url, await page.content())
                await _close_browser_after_preview()
                return result

            print("Geen geldige Odido-sessie gevonden; opnieuw inloggen is nodig.")
            username = input("Mijn Odido e-mailadres: ").strip()
            password = input("Wachtwoord (zichtbaar tijdens invoer): ")
            if not username or not password:
                print("E-mailadres en wachtwoord zijn verplicht.", file=sys.stderr)
                return 2

            cookie_rejected = False
            for frame in page.frames:
                for label in ("Alles weigeren", "Weigeren", "Reject all", "Reject"):
                    try:
                        button = frame.get_by_role(
                            "button", name=re.compile(f"^{re.escape(label)}$", re.IGNORECASE)
                        ).first
                        if await button.is_visible():
                            await button.click()
                            cookie_rejected = True
                            print("Cookiekeuze automatisch geweigerd.")
                            break
                    except Exception:
                        continue
                if cookie_rejected:
                    break

            try:
                email_input = page.locator(
                    '[data-interaction-id="login-username"], input[type="email"]'
                ).first
                password_input = page.locator(
                    '[data-interaction-id="login-password"], input[type="password"]'
                ).first
                await email_input.fill(username)
                await password_input.fill(password)
                login_button = page.locator(
                    '[data-interaction-id="login-login-button"]'
                ).first
                if not await login_button.is_visible():
                    login_button = password_input.locator(
                        "xpath=ancestor::form"
                    ).get_by_role("button", name=re.compile("inloggen", re.IGNORECASE)).first
                await login_button.click()
                print("E-mailadres en wachtwoord automatisch verzonden.")
            except Exception as err:
                print(f"Loginformulier niet automatisch bediend: {err}")
                print("Neem het Edge-venster handmatig over en rond de login af.")

            code_inputs = []
            visible_field_descriptions: list[str] = []
            for _ in range(60):
                code_inputs = []
                visible_field_descriptions = []
                single_character_inputs = []
                visible_inputs = page.locator("input:visible")
                for index in range(await visible_inputs.count()):
                    field = visible_inputs.nth(index)
                    details = " ".join(
                        filter(
                            None,
                            [
                                await field.get_attribute("name"),
                                await field.get_attribute("id"),
                                await field.get_attribute("placeholder"),
                                await field.get_attribute("autocomplete"),
                            ],
                        )
                    ).lower()
                    field_type = (await field.get_attribute("type") or "text").lower()
                    if field_type in ("hidden", "password", "email"):
                        continue
                    visible_field_descriptions.append(
                        f"type={field_type}, kenmerken={details or '(geen)'}"
                    )
                    if (await field.get_attribute("maxlength")) == "1":
                        single_character_inputs.append(field)
                    if any(
                        marker in details
                        for marker in (
                            "code",
                            "otp",
                            "verification",
                            "verificatie",
                            "one-time",
                            "token",
                            "twofactor",
                            "two-factor",
                            "authenticator",
                        )
                    ):
                        code_inputs.append(field)
                if not code_inputs and 4 <= len(single_character_inputs) <= 8:
                    code_inputs = single_character_inputs
                if code_inputs:
                    break
                await page.wait_for_timeout(500)

            if code_inputs:
                print("Odido 2FA-veld automatisch gevonden.")
                code = input("2FA-code (zichtbaar tijdens invoer): ").strip()
                if not code:
                    print("Geen code ingevuld.", file=sys.stderr)
                    return 2

                one_character_fields = True
                for field in code_inputs:
                    if (await field.get_attribute("maxlength")) != "1":
                        one_character_fields = False
                        break
                if one_character_fields and len(code_inputs) >= len(code):
                    for field, character in zip(code_inputs, code, strict=False):
                        await field.fill(character)
                else:
                    await code_inputs[0].fill(code)

                submitted = False
                for label in (
                    "Bevestigen",
                    "Verifiëren",
                    "Verder",
                    "Doorgaan",
                    "Inloggen",
                    "Confirm",
                    "Verify",
                    "Continue",
                ):
                    button = page.get_by_role(
                        "button", name=re.compile(label, re.IGNORECASE)
                    ).first
                    try:
                        if await button.is_visible():
                            await button.click()
                            submitted = True
                            break
                    except Exception:
                        continue
                if not submitted:
                    await code_inputs[-1].press("Enter")
                print("2FA-code automatisch ingevuld en verzonden.")
                await page.wait_for_timeout(2500)
            else:
                print("Geen 2FA-veld automatisch gevonden.")
                if visible_field_descriptions:
                    print("Zichtbare velden (zonder waarden):")
                    for description in visible_field_descriptions:
                        print(f"- {description}")

            if "/login" in page.url.lower():
                print("De automatische login is nog niet afgerond.")
                print("Rond de resterende stap handmatig af in Edge.")
                if not await _wait_for_browser_login(page):
                    print(
                        "De login werd niet binnen 5 minuten afgerond.",
                        file=sys.stderr,
                    )
                    return 2

            print(f"Automatisch navigeren naar: {args.usage_url}")
            await page.goto(args.usage_url, wait_until="domcontentloaded")
            try:
                await page.wait_for_load_state("networkidle", timeout=10_000)
            except Exception:
                # Analytics and chat scripts can keep the network active.
                pass

            final_url = page.url
            html = await page.content()
            result = _show_result(args, final_url, html)
            await _close_browser_after_preview()
            return result
        finally:
            try:
                await browser.storage_state(path=storage_state_file)
                print("Odido-sessiecookies lokaal bewaard voor de volgende run.")
            except Exception as err:
                print(
                    f"Waarschuwing: browsersessie kon niet worden bewaard: {err}",
                    file=sys.stderr,
                )
            await browser.close()


async def _run(args: argparse.Namespace) -> int:
    if args.browser:
        return await _run_browser(args)

    try:
        import aiohttp
    except ModuleNotFoundError:
        print(
            "aiohttp ontbreekt. Installeer eerst: "
            r".\.venv\Scripts\python -m pip install -r requirements-local.txt",
            file=sys.stderr,
        )
        return 2

    from custom_components.odido_mobile_usage.api import (
        OdidoClient,
        OdidoError,
    )

    print("Lokale Odido-check")
    print("Je gegevens worden alleen rechtstreeks naar https://www.odido.nl gestuurd.")
    username = input("Mijn Odido e-mailadres: ").strip()
    password = input("Wachtwoord (zichtbaar tijdens invoer): ")
    if not username or not password:
        print("E-mailadres en wachtwoord zijn verplicht.", file=sys.stderr)
        return 2

    try:
        async with aiohttp.ClientSession() as session:
            client = OdidoClient(
                session,
                username,
                password,
                usage_url=args.usage_url,
            )

            print("1/3 Loginformulier ophalen en inloggegevens controleren...")
            needs_code = await client.async_start_login()
            if needs_code:
                print("2/3 Odido vraagt om een bevestigingscode.")
                code = input("Code uit e-mail, sms of authenticator (zichtbaar): ").strip()
                if not code:
                    print("Geen code ingevuld.", file=sys.stderr)
                    return 2
                await client.async_submit_code(code)
            else:
                print("2/3 Geen extra bevestigingscode gevraagd.")

            print(f"3/3 Verbruikspagina ophalen: {args.usage_url}")
            final_url, html = await client.async_get_usage_page()

            return _show_result(args, final_url, html)
    except OdidoError as err:
        print(f"\nOdido-check mislukt: {err}", file=sys.stderr)
        return 1


def main() -> int:
    try:
        return asyncio.run(_run(_arguments()))
    except (KeyboardInterrupt, EOFError):
        print("\nCheck afgebroken.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
