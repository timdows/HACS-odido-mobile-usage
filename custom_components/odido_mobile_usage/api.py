"""Small, traceable client for the Mijn Odido website.

Odido does not publish a consumer usage API. This client intentionally models
the website forms instead of relying on browser automation. Keep all website
specific behavior in this module so changes can be debugged safely.
"""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import json
import logging
import re
from typing import Any
from urllib.parse import urljoin

from aiohttp import ClientError, ClientSession

from .const import DEFAULT_USAGE_URL, LOGIN_URL

_LOGGER = logging.getLogger(__name__)


class OdidoError(Exception):
    """Base Odido error."""


class OdidoConnectionError(OdidoError):
    """The Odido website could not be reached."""


class OdidoInvalidAuth(OdidoError):
    """Credentials or verification code were rejected."""


class OdidoVerificationRequired(OdidoError):
    """A verification code is required."""


class OdidoParseError(OdidoError):
    """The website response no longer has the expected shape."""


@dataclass(slots=True)
class HtmlForm:
    """A parsed HTML form."""

    action: str = ""
    method: str = "post"
    fields: dict[str, str] | None = None
    password_field: str | None = None
    code_field: str | None = None

    def __post_init__(self) -> None:
        if self.fields is None:
            self.fields = {}


class _FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.forms: list[HtmlForm] = []
        self._current: HtmlForm | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form":
            self._current = HtmlForm(
                action=attributes.get("action") or "",
                method=(attributes.get("method") or "post").lower(),
            )
            self.forms.append(self._current)
            return
        if tag not in ("input", "button") or self._current is None:
            return
        name = attributes.get("name")
        if not name:
            return
        input_type = (attributes.get("type") or "text").lower()
        self._current.fields[name] = attributes.get("value") or ""
        if input_type == "password":
            self._current.password_field = name
        lowered = f"{name} {attributes.get('id', '')} {attributes.get('placeholder', '')}".lower()
        if input_type not in ("hidden", "submit", "button") and any(
            word in lowered for word in ("code", "otp", "token", "verification", "verificatie")
        ):
            self._current.code_field = name


def parse_forms(html: str) -> list[HtmlForm]:
    """Parse forms without adding a third-party HTML dependency."""
    parser = _FormParser()
    parser.feed(html)
    return parser.forms


def _find_login_form(forms: list[HtmlForm]) -> HtmlForm | None:
    return next((form for form in forms if form.password_field), None)


def _find_code_form(forms: list[HtmlForm]) -> HtmlForm | None:
    return next((form for form in forms if form.code_field), None)


def _looks_logged_in(url: str, html: str) -> bool:
    lowered = html.lower()
    return "/login" not in url.lower() and not (
        "wachtwoord" in lowered and "inloggen" in lowered and "type=\"password\"" in lowered
    )


@dataclass(frozen=True, slots=True)
class UsageData:
    """Normalized usage data exposed to Home Assistant."""

    used_gb: float | None = None
    remaining_gb: float | None = None
    limit_gb: float | None = None
    percentage: float | None = None
    phone_number: str | None = None
    period_end: str | None = None
    plan_name: str | None = None
    subscription_type: str | None = None
    contract_end_date: str | None = None
    contract_duration_months: int | None = None
    products: tuple[str, ...] = ()
    last_invoice_amount: float | None = None
    average_invoice_amount: float | None = None
    last_invoice_nl_data_mb: float | None = None
    last_invoice_abroad_data_mb: float | None = None
    extra_costs: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "used_gb": self.used_gb,
            "remaining_gb": self.remaining_gb,
            "limit_gb": self.limit_gb,
            "percentage": self.percentage,
            "phone_number": self.phone_number,
            "period_end": self.period_end,
            "plan_name": self.plan_name,
            "subscription_type": self.subscription_type,
            "contract_end_date": self.contract_end_date,
            "contract_duration_months": self.contract_duration_months,
            "products": list(self.products),
            "last_invoice_amount": self.last_invoice_amount,
            "average_invoice_amount": self.average_invoice_amount,
            "last_invoice_nl_data_mb": self.last_invoice_nl_data_mb,
            "last_invoice_abroad_data_mb": self.last_invoice_abroad_data_mb,
            "extra_costs": self.extra_costs,
        }


def _to_gb(value: str, unit: str) -> float:
    if "," in value:
        normalized = value.replace(".", "").replace(",", ".")
    elif value.count(".") == 1 and len(value.rsplit(".", 1)[1]) != 3:
        normalized = value
    else:
        normalized = value.replace(".", "")
    number = float(normalized)
    # Mobile providers display data allowances using decimal units:
    # 1,000 MB equals 1 GB on the Mijn Odido dashboard.
    return round(number / 1000, 3) if unit.lower() == "mb" else number


def _optional_float(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _optional_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _analytics_customer(html: str) -> dict[str, Any]:
    """Read only the Customer object from embedded TMNL analytics JSON."""
    marker = "TMNL.Analytics.register("
    start = html.find(marker)
    if start == -1:
        return {}
    try:
        payload, _ = json.JSONDecoder().raw_decode(html[start + len(marker) :])
    except (json.JSONDecodeError, TypeError):
        return {}
    customer = payload.get("Customer") if isinstance(payload, dict) else None
    return customer if isinstance(customer, dict) else {}


def parse_usage(html: str) -> UsageData:
    """Extract common usage representations from HTML or embedded JSON.

    This is intentionally isolated and tested. Once an authenticated response
    is available, add its exact keys here rather than spreading selectors
    throughout the integration.
    """
    customer = _analytics_customer(html)
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    used = remaining = limit = percentage = None

    patterns = {
        "used": r"(?:verbruikt|gebruikt|used)[^0-9]{0,30}([0-9.,]+)\s*(GB|MB)",
        "remaining": r"(?:over|resterend|remaining)[^0-9]{0,30}([0-9.,]+)\s*(GB|MB)",
        "limit": r"(?:bundel|limiet|totaal|total)[^0-9]{0,30}([0-9.,]+)\s*(GB|MB)",
        "fraction": r"([0-9.,]+)\s*(GB|MB)\s*(?:van|of)\s*([0-9.,]+)\s*(GB|MB)",
        "remaining_fraction": (
            r"([0-9.,]+)\s*(GB|MB)\s*(?:over|resterend|remaining)\s*"
            r"(?:van|of)\s*([0-9.,]+)\s*(GB|MB)"
        ),
        "percentage": r"([0-9.,]+)\s*%",
    }
    remaining_fraction = re.search(
        patterns["remaining_fraction"], text, re.IGNORECASE
    )
    if remaining_fraction:
        remaining = _to_gb(
            remaining_fraction.group(1), remaining_fraction.group(2)
        )
        limit = _to_gb(
            remaining_fraction.group(3), remaining_fraction.group(4)
        )
        used = max(round(limit - remaining, 3), 0)
    fraction = re.search(patterns["fraction"], text, re.IGNORECASE)
    if fraction and remaining_fraction is None:
        used = _to_gb(fraction.group(1), fraction.group(2))
        limit = _to_gb(fraction.group(3), fraction.group(4))
    for key in ("used", "remaining", "limit"):
        match = re.search(patterns[key], text, re.IGNORECASE)
        if match and remaining_fraction is None:
            value = _to_gb(match.group(1), match.group(2))
            if key == "used":
                used = value
            elif key == "remaining":
                remaining = value
            else:
                limit = value
    match = re.search(patterns["percentage"], text, re.IGNORECASE)
    if match:
        percentage = float(match.group(1).replace(",", "."))
    if used is not None and limit:
        percentage = round(used / limit * 100, 1)
    if remaining is None and used is not None and limit is not None:
        remaining = max(round(limit - used, 3), 0)

    phone = re.search(r"(?:\+31|0)6[\s-]?[0-9]{8}", text)
    period = re.search(
        r"(?:tot|t/m|until)[^0-9]{0,10}([0-3]?\d[-/]\d{1,2}[-/]\d{2,4})",
        text,
        re.IGNORECASE,
    )
    extra_costs_match = re.search(
        r"extra\s*kosten.{0,80}?€\s*([0-9.,]+)", text, re.IGNORECASE
    )

    products = tuple(
        product["ProductName"]
        for product in customer.get("Products", [])
        if isinstance(product, dict)
        and isinstance(product.get("ProductName"), str)
    )
    last_invoice = customer.get("LastInvoice", {})
    if not isinstance(last_invoice, dict):
        last_invoice = {}
    breakdowns = {
        item.get("Code"): item
        for item in last_invoice.get("Breakdowns", [])
        if isinstance(item, dict) and isinstance(item.get("Code"), str)
    }

    def breakdown_mb(code: str) -> float | None:
        item = breakdowns.get(code)
        if not item or str(item.get("UnitType", "")).lower() != "kb":
            return None
        value = _optional_float(item.get("Value"))
        return round(value / 1000, 3) if value is not None else None

    if used is None and remaining is None and limit is None and percentage is None:
        # Include a short structural fingerprint in debug logs, never page data.
        _LOGGER.debug("No usage values found (response length=%d)", len(html))
        raise OdidoParseError("No mobile usage values were found in the Odido response")
    return UsageData(
        used_gb=used,
        remaining_gb=remaining,
        limit_gb=limit,
        percentage=percentage,
        phone_number=phone.group(0) if phone else None,
        period_end=period.group(1) if period else None,
        plan_name=customer.get("CurrentRateplanDescription"),
        subscription_type=customer.get("CurrentSubscriptionType")
        or customer.get("SubscriptionType"),
        contract_end_date=customer.get("EndDate"),
        contract_duration_months=_optional_int(customer.get("ContractDuration")),
        products=products,
        last_invoice_amount=_optional_float(last_invoice.get("Amount")),
        average_invoice_amount=_optional_float(customer.get("AverageInvoiceAmount")),
        last_invoice_nl_data_mb=breakdown_mb("DATAV"),
        last_invoice_abroad_data_mb=breakdown_mb("INTB"),
        extra_costs=(
            _optional_float(extra_costs_match.group(1)) if extra_costs_match else None
        ),
    )


class OdidoClient:
    """Client for the Mijn Odido website."""

    def __init__(
        self,
        session: ClientSession,
        username: str,
        password: str,
        *,
        usage_url: str = DEFAULT_USAGE_URL,
        cookies: dict[str, str] | None = None,
    ) -> None:
        self._session = session
        self.username = username
        self._password = password
        self.usage_url = usage_url
        self._pending_form: HtmlForm | None = None
        self._pending_url: str | None = None
        if cookies:
            self._session.cookie_jar.update_cookies(cookies)

    async def _get_text(self, url: str) -> tuple[str, str]:
        try:
            async with self._session.get(url) as response:
                response.raise_for_status()
                return str(response.url), await response.text()
        except ClientError as err:
            raise OdidoConnectionError(str(err)) from err

    async def _post_form(self, url: str, data: dict[str, str]) -> tuple[str, str]:
        try:
            async with self._session.post(url, data=data) as response:
                response.raise_for_status()
                return str(response.url), await response.text()
        except ClientError as err:
            raise OdidoConnectionError(str(err)) from err

    async def async_start_login(self) -> bool:
        """Submit credentials. Return True when a code is required."""
        url, html = await self._get_text(LOGIN_URL)
        form = _find_login_form(parse_forms(html))
        if form is None or form.password_field is None:
            raise OdidoParseError("Could not find the Odido login form")
        username_field = next(
            (name for name in form.fields if "user" in name.lower() or "email" in name.lower()),
            None,
        )
        if username_field is None:
            raise OdidoParseError("Could not identify the username field")
        data = dict(form.fields)
        data[username_field] = self.username
        data[form.password_field] = self._password
        post_url = urljoin(url, form.action)
        result_url, result_html = await self._post_form(post_url, data)
        code_form = _find_code_form(parse_forms(result_html))
        if code_form is not None:
            self._pending_form = code_form
            self._pending_url = result_url
            return True
        if _looks_logged_in(result_url, result_html):
            return False
        raise OdidoInvalidAuth("Odido rejected the username or password")

    async def async_submit_code(self, code: str) -> None:
        """Submit the emailed/SMS verification code."""
        if self._pending_form is None or self._pending_form.code_field is None:
            raise OdidoParseError("No verification challenge is pending")
        data = dict(self._pending_form.fields)
        data[self._pending_form.code_field] = code
        url = urljoin(self._pending_url or LOGIN_URL, self._pending_form.action)
        result_url, result_html = await self._post_form(url, data)
        if not _looks_logged_in(result_url, result_html):
            raise OdidoInvalidAuth("Odido rejected the verification code")
        self._pending_form = None
        self._pending_url = None

    async def async_validate_session(self) -> bool:
        url, html = await self._get_text(self.usage_url)
        return _looks_logged_in(url, html)

    async def async_get_usage(self) -> UsageData:
        """Fetch and normalize the current usage page."""
        _, html = await self.async_get_usage_page()
        return parse_usage(html)

    async def async_get_usage_page(self) -> tuple[str, str]:
        """Fetch the authenticated usage page for local troubleshooting."""
        url, html = await self._get_text(self.usage_url)
        if not _looks_logged_in(url, html):
            raise OdidoInvalidAuth("The Odido session has expired")
        return url, html

    def export_cookies(self) -> dict[str, str]:
        """Export session cookies for the config entry."""
        return {cookie.key: cookie.value for cookie in self._session.cookie_jar}

    def debug_summary(self) -> str:
        """Return a safe summary for logs and diagnostics."""
        return json.dumps(
            {
                "usage_url": self.usage_url,
                "cookie_names": sorted(self.export_cookies()),
                "verification_pending": self._pending_form is not None,
            },
            sort_keys=True,
        )
