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
    assert usage.used_gb == 0.512
    assert usage.remaining_gb == 1.024


def test_parse_odido_dashboard_remaining_allowance() -> None:
    usage = parse_usage(
        "<section>Internet NL &amp; EU 1.610 MB over van 10.000 MB</section>"
        "<section>Extra kosten Deze maand € 0,00</section>"
        '<div style="width: 0%"></div>'
    )
    assert usage.remaining_gb == 1.61
    assert usage.limit_gb == 10
    assert usage.used_gb == 8.39
    assert usage.percentage == 83.9


def test_parse_safe_dashboard_analytics_fields() -> None:
    usage = parse_usage(
        '<div>1.610 MB over van 10.000 MB</div><div>Extra kosten € 0,00</div>'
        '<script>TMNL.Analytics.register({'
        '"Request":{"BSID":"must-not-be-exposed"},'
        '"Customer":{'
        '"CustomerNumber":"private","UserName":"private@example.test",'
        '"PostalCode":"0000AA","VKFE":"must-not-be-exposed",'
        '"ContractDuration":"24","EndDate":"2028-01-02",'
        '"CurrentRateplanDescription":"Test Plan",'
        '"CurrentSubscriptionType":"simonly",'
        '"Products":[{"ProductCode":"DATA","ProductName":"10 GB"}],'
        '"AverageInvoiceAmount":"18.055",'
        '"LastInvoice":{"InvoiceNumber":"private","Amount":"17.99",'
        '"Breakdowns":['
        '{"Code":"DATAV","UnitType":"KB","Value":"3448579"},'
        '{"Code":"INTB","UnitType":"KB","Value":"5400113"}'
        ']}}});</script>'
    )
    assert usage.plan_name == "Test Plan"
    assert usage.subscription_type == "simonly"
    assert usage.contract_duration_months == 24
    assert usage.contract_end_date == "2028-01-02"
    assert usage.products == ("10 GB",)
    assert usage.last_invoice_amount == 17.99
    assert usage.average_invoice_amount == 18.055
    assert usage.last_invoice_nl_data_mb == 3448.579
    assert usage.last_invoice_abroad_data_mb == 5400.113
    assert usage.extra_costs == 0
    result = usage.as_dict()
    assert "CustomerNumber" not in result
    assert "UserName" not in result
    assert "VKFE" not in result
