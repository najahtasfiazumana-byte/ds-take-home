"""Unit tests for the red-flag rules and the automatic checks. Run with: just test"""

import copy

import pytest

from summariser.checks import check, extract_numbers, parse_rating
from summariser.data import by_id, load_companies
from summariser.facts import build_facts, rm
from summariser.flags import find_flags, rating

COMPANIES = by_id(load_companies())


def codes(reg: str) -> set[str]:
    return {f.code for f in find_flags(build_facts(COMPANIES[reg]))}


def rate(reg: str) -> str:
    return rating(find_flags(build_facts(COMPANIES[reg])))


# ---------- the traps found while exploring the data ----------


def test_healthy_numbers_but_winding_up_is_red():
    assert "status_not_active" in codes("SYN-000545")
    assert rate("SYN-000545") == "red"


def test_negative_equity_is_caught_and_leverage_ignored():
    f = build_facts(COMPANIES["SYN-000451"])
    assert f["financials"]["negative_equity"]
    assert f["financials"]["debt_to_equity_latest"] is None  # the -106x ratio means nothing
    assert "negative_equity" in codes("SYN-000451")


def test_suing_customers_is_not_a_risk():
    # SYN-000267 is only ever the plaintiff
    assert not {"pending_cases_against", "judgments_against"} & codes("SYN-000267")
    assert "plaintiff_cases" in codes("SYN-000267")


def test_profitable_but_pending_winding_up_petition_is_red():
    assert "winding_up_petition_pending" in codes("SYN-001389")
    assert rate("SYN-001389") == "red"


@pytest.mark.parametrize("reg", ["SYN-000302", "SYN-000333", "SYN-001203"])
def test_no_financials(reg):
    assert "no_financials" in codes(reg)


def test_missing_year_and_stale_accounts():
    assert "missing_years" in codes("SYN-000286")
    assert "stale_accounts" in codes("SYN-000545")  # FY ended 2024-03-31: 21 months old


def test_clean_company_is_green():
    assert rate("SYN-001645") == "green"


# ---------- the checks ----------


def test_money_formatting():
    assert rm(13_006_124) == "RM 13.0m"
    assert rm(-275_562) == "-RM 276k"


def test_number_extraction_ignores_ids_and_years():
    nums = [v for _, v, _ in extract_numbers("SYN-000545 FY2024 revenue RM 13.0m, up 2.5%, Director 2, since 2019")]
    assert nums == [13_000_000, 2.5]


def test_rating_parser():
    assert parse_rating("**🔴 High risk**\n\n**Red flags**") == "red"
    assert parse_rating("**🟢 No major red flags**\n\n**Red flags**\n- None found") == "green"
    assert parse_rating("Rating: Amber\nRed flags: ...") == "amber"


def test_checks_catch_a_bad_summary():
    bad = "🟢 Green\nBakery with revenue RM 7.7m and low leverage. Being sued. No financial statements."
    r = check(bad, COMPANIES["SYN-000451"])
    assert r["rating"] == "green" and r["rules_rating"] == "red"
    assert "RM 7.7m" in r["unverified_numbers"]
    assert "negative_equity" in r["high_missed"]
    assert any("no financials" in x for x in r["invented"])
    assert any("debt low" in x for x in r["invented"])


def test_negation_is_not_an_invented_risk():
    ok = "🟢 Green\nProfitable every year with no losses; no court cases."
    assert check(ok, COMPANIES["SYN-001645"])["invented"] == []


def test_changing_the_record_changes_the_flags():
    c = copy.deepcopy(COMPANIES["SYN-001645"])
    c["profile"]["status"] = "Winding up"
    assert rating(find_flags(build_facts(c))) == "red"


def test_lookalike_characters_do_not_fool_the_checks():
    # gpt-oss writes non-breaking hyphens (U+2011) and narrow spaces (U+202F)
    text = (
        "**🔴 High risk**\n- Pending winding‑up petition (filed 2022‑12‑15, RM 356k)\n"
        "- Latest accounts 12 months old; no FY2023 accounts (missing)\n"
        "SYN‑000286, incorporated 20 Nov 2017, year ended Dec 31, 2024."
    )
    r = check(text, COMPANIES["SYN-000286"])
    assert "winding_up_petition_pending" not in r["flags_missed"]
    assert r["unverified_numbers"] == []


def test_loss_of_customers_is_not_a_claimed_loss():
    # SYN-000476 is profitable every year, with falling revenue
    ok = "🟡 Amber\nRevenue fell, maybe from loss of key customers; thin margins could push the firm into loss."
    assert check(ok, COMPANIES["SYN-000476"])["invented"] == []
    bad = "🟡 Amber\nThe company made a net loss in FY2024."
    assert "claims losses" in check(bad, COMPANIES["SYN-000476"])["invented"]


def test_every_red_flag_has_a_plain_english_meaning():
    from summariser.flags import meaning

    for c in COMPANIES.values():
        for f in find_flags(build_facts(c)):
            if f.severity != "note":
                assert meaning(f.code), f"no meaning for {f.code}"
