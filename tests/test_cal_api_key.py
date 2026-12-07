"""The optional CAL API key: read from CAL_API_KEY, never shown (#402, #403)."""

from __future__ import annotations

import pickle

import pytest

from cal_mcp.api_key import (
    CAL_API_KEY_ENV,
    KEY_REQUEST,
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKey,
)

SECRET = "cal_TESTONLYSECRETVALUE0123"


def test_environment_variable_name_is_the_one_cal_documents() -> None:
    assert CAL_API_KEY_ENV == "CAL_API_KEY"


@pytest.mark.parametrize("environ", [{}, {"CAL_API_KEY": ""}, {"CAL_API_KEY": "  \n\t "}])
def test_absent_or_blank_key_is_missing(environ: dict[str, str]) -> None:
    setting = ApiKeySetting.from_environment(environ)
    assert setting.status is ApiKeyStatus.MISSING
    assert setting.key is None


def test_lowercase_variable_is_not_read() -> None:
    # Environment names are case-sensitive on macOS and Linux; only CAL_API_KEY counts.
    setting = ApiKeySetting.from_environment({"cal_api_key": SECRET})
    assert setting.status is ApiKeyStatus.MISSING


def test_surrounding_whitespace_is_trimmed() -> None:
    setting = ApiKeySetting.from_environment({"CAL_API_KEY": f"  {SECRET}\n"})
    assert setting.status is ApiKeyStatus.CONFIGURED
    assert setting.key is not None
    assert setting.key.header_value() == SECRET


@pytest.mark.parametrize(
    "value",
    [
        "cal key with spaces",
        "cal_key\x00",
        "cal_key\x7f",
        "cal_kéy",
        '"' + "x" * 513 + '"',
        "x" * 513,
    ],
)
def test_value_that_cannot_be_a_header_is_invalid(value: str) -> None:
    setting = ApiKeySetting.from_environment({"CAL_API_KEY": value})
    assert setting.status is ApiKeyStatus.INVALID
    assert setting.key is None


@pytest.mark.parametrize("render", [repr, str, lambda item: f"{item}", lambda item: f"{item!r}"])
def test_key_and_setting_never_render_the_secret(render: object) -> None:
    assert callable(render)
    key = CalApiKey(SECRET)
    setting = ApiKeySetting.from_environment({"CAL_API_KEY": SECRET})
    for item in (key, setting):
        assert SECRET not in render(item)


def test_key_cannot_be_pickled() -> None:
    with pytest.raises(TypeError):
        pickle.dumps(CalApiKey(SECRET))


def test_invalid_key_construction_error_does_not_echo_the_value() -> None:
    with pytest.raises(ValueError) as excinfo:
        CalApiKey("secret with space")
    assert "secret with space" not in str(excinfo.value)


def test_key_request_offers_cal_contact_template_and_setup_without_identity() -> None:
    assert KEY_REQUEST["guide_url"] == "https://cal.huc.edu/cal-api-guide.html"
    assert KEY_REQUEST["email_to"] == "skaufman@huc.edu"
    assert KEY_REQUEST["email_subject"] == "CAL JSON API access request"
    body = KEY_REQUEST["email_body"]
    for placeholder in ("[Your name]", "[Your affiliation]", "[Brief description]"):
        assert placeholder in body
    assert "getlex" in body
    assert "CAL_API_KEY" in KEY_REQUEST["configure"]
    assert "chat" in KEY_REQUEST["configure"]
