"""Tests for the website parsers (no Home Assistant dependency required)."""

from custom_components.odido_mobile_usage.api import parse_forms, parse_usage


def test_parse_login_form() -> None:
    forms = parse_forms('<form action="/login"><input type="hidden" name="csrf" value="safe"><input name="Username"><input type="password" name="Password"></form>')
    assert forms[0].action == "/login"
    assert forms[0].fields["csrf"] == "safe"
    assert forms[0].password_field == "Password"


def test_parse_verification_form() -> None:
    forms = parse_forms('<form action="/verify"><input type="hidden" name="csrf" value="safe"><input name="VerificationCode"></form>')
    assert forms[0].code_field == "VerificationCode"


def test_parse_usage_fraction() -> None:
    usage = parse_usage("<div>12,5 GB van 50 GB gebruikt</div>")
    assert usage.used_gb == 12.5
    assert usage.limit_gb == 50
    assert usage.remaining_gb == 37.5
    assert usage.percentage == 25


def test_parse_usage_mb() -> None:
    usage = parse_usage("<div>Verbruikt: 512 MB. Resterend: 1.024 MB</div>")
    assert usage.used_gb == 0.5
    assert usage.remaining_gb == 1
