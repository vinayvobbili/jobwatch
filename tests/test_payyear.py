"""Pay by the year: base, bonus and equity as yearly dollars, the sign-on apart as one-time, a total a year and a first
year. Every figure in the data is made up."""

import pytest

from jobwatch import payyear


def test_rsus_in_dollars_over_four_years_are_a_quarter_a_year():
    e = payyear.equity("80K RSUs over 4 years")
    assert (e["state"], e["annual"], e["grant"], e["years"], e["assumed"]) == ("valued", 20000, 80000, 4, False)
    assert e["label"] == "about $20K a year"
    assert "$80K over 4 years" in e["detail"]


def test_no_vesting_said_assumes_four_years_and_says_so():
    e = payyear.equity("$60K RSUs")
    assert (e["annual"], e["years"], e["assumed"]) == (15000, 4, True)
    assert "4-year vesting assumed" in e["detail"]


def test_a_vesting_length_said_is_used():
    assert payyear.equity("$90K RSUs vesting over 3 years")["annual"] == 30000
    assert payyear.equity("$100K of RSUs, five year vest")["annual"] == 20000
    assert payyear.equity("$100K RSUs, 1 year cliff, 4 year vest")["annual"] == 25000  # the cliff is not the vesting


def test_a_yearly_figure_is_taken_as_it_is():
    e = payyear.equity("$25K a year in RSUs")
    assert (e["annual"], e["years"], e["assumed"]) == (25000, 1, False)
    assert payyear.equity("30K/yr RSU")["annual"] == 30000
    assert payyear.equity("$40K annually")["annual"] == 40000


def test_shares_at_a_price_and_options_by_their_spread_over_the_strike():
    e = payyear.equity("2000 RSU; secondary 20/share")
    assert (e["grant"], e["annual"]) == (40000, 10000)
    e = payyear.equity("1000 ISO at 10 strike + 2000 RSU; secondary 20/share")
    assert (e["grant"], e["annual"]) == (50000, 12500)
    assert "1,000 ISO" in e["detail"] and "$10 spread" in e["detail"] and "2,000 RSU" in e["detail"]
    assert payyear.equity("1000 options, strike $10, share price $18.50")["grant"] == 8500


def test_options_under_water_are_worth_nothing_and_it_is_said():
    e = payyear.equity("1000 ISO at 30 strike; secondary 20/share")
    assert (e["state"], e["annual"]) == ("valued", 0) and "under water" in e["detail"]


@pytest.mark.parametrize("said, why", [
    ("4000 RSU", "no share price"),
    ("1000 ISO, secondary 20/share", "no strike price"),
    ("1000 ISO at 10 strike", "no share price"),
    ("some RSUs, amount to come", "no amount"),
    ("$80K RSUs, vesting TBD", "vesting unclear"),
    ("$80K RSUs over a few years", "vesting unclear"),
    ("$80K RSUs, vesting depends on performance", "vesting unclear"),
    ("$80K RSUs over 4 years or over 3 years", "vesting unclear"),
])
def test_equity_that_cannot_be_turned_into_a_number_says_why_and_is_never_guessed(said, why):
    e = payyear.equity(said)
    assert e["state"] == "not valued" and e["annual"] is None and why in e["reason"]
    assert e["label"] == "not valued"


@pytest.mark.parametrize("said", [
    "30-40K per Dana Example; per year or grant not confirmed",
    "40K per year or grant",
    "40K a year or total?",
    "$40K annual or total",
    "$40K total or annual",
    "40K annually or one-time",
    "40K annual/total",
    "$40K per year or per grant",
    "40K a year or over 4 years",
    "40K, grant or per year",
    "40K per year or the whole grant",
    "40K per year not confirmed",
    "40K a year, not confirmed",
    "40K a year (unconfirmed)",
    "$40K yearly, to be confirmed",
    "40K RSUs, whether annual hasn't been confirmed",
    "$40K RSUs; period not specified",
    "40K RSUs, didn't say if per year",
])
def test_a_period_left_open_is_not_read_as_yearly(said):
    e = payyear.equity(said)
    assert (e["state"], e["reason"], e["low"], e["high"]) == ("not valued", "per year or grant not said", None, None)
    b = payyear.breakdown({"base": "180K", "equity": said})
    assert b["total"]["low"] == b["total"]["high"] == 180000
    assert "equity not valued (per year or grant not said)" in b["total"]["note"]


@pytest.mark.parametrize("said", ["$80K RSUs, vesting not confirmed", "$80K RSUs, vesting unconfirmed",
                                  "$80K RSUs over 4 years, not yet confirmed", "$80K RSUs; vesting TBC"])
def test_a_vesting_not_confirmed_is_unclear(said):
    assert payyear.equity(said)["reason"] == "vesting unclear"


@pytest.mark.parametrize("said, annual", [
    ("40K a year", 40000),
    ("40K per year", 40000),
    ("40K per year per Dana Example", 40000),
    ("$40K a year, share count not confirmed", 40000),
    ("98K RSUs over 3 years", 32667),
    ("$80K grant over 4 years, not confirmed in writing", 20000),
    ("40K per Dana Example", 10000),  # "per someone" is who said it, not a rate: the usual vesting is assumed
    ("40K RSUs per the recruiter, over 4 years", 10000),
])
def test_yearly_words_and_grants_still_read_and_per_someone_is_no_rate(said, annual):
    assert payyear.equity(said)["annual"] == annual


def test_a_range_of_equity_gives_a_range_not_its_high_end():
    e = payyear.equity("30-40K a year")
    assert (e["low"], e["high"], e["annual"], e["grant"]) == (30000, 40000, None, None)
    assert e["label"] == "about $30K–$40K a year" and e["detail"] == "$30K–$40K a year, as said"
    e = payyear.equity("$60K to $80K RSUs over 4 years")
    assert (e["low"], e["high"]) == (15000, 20000)
    e = payyear.equity("1000-2000 RSU; secondary 20/share")
    assert (e["low"], e["high"]) == (5000, 10000)
    assert "1,000 RSU x $20 to 2,000 RSU x $20" in e["detail"]
    assert payyear.equity("2026 - 40K RSUs")["annual"] == 10000  # a year and a figure, no range
    b = payyear.breakdown({"base": "180K", "equity": "30-40K a year"})
    assert (b["total"]["low"], b["total"]["high"]) == (210000, 220000)


@pytest.mark.parametrize("said", ["15K per year or total not confirmed", "15K annual or one-time?",
                                  "15K a year, not confirmed", "$15K; period unknown",
                                  "10% per year or one-time"])
def test_a_bonus_with_the_period_left_open_is_not_valued(said):
    b = payyear.bonus(said, (180000, 180000))
    assert (b["state"], b["reason"]) == ("not valued", "per year or total not said")


@pytest.mark.parametrize("said, low", [("15K a year", 15000), ("15K per year per Dana Example", 15000),
                                       ("15K target, start date not confirmed", 15000),
                                       ("10% target, payout date not confirmed", 18000)])
def test_a_yearly_bonus_still_reads(said, low):
    assert payyear.bonus(said, (180000, 180000))["low"] == low


def test_no_equity_is_not_given_never_zero():
    for said in (None, "", "  "):
        e = payyear.equity(said)
        assert (e["state"], e["annual"], e["label"]) == ("not given", None, "not given")


def test_a_bonus_percent_is_a_share_of_base_for_the_year_whatever_the_payout_dates():
    b = payyear.bonus("7% target paid twice a year", (180000, 180000))
    assert (b["state"], b["low"], b["high"], b["pct"]) == ("valued", 12600, 12600, "7%")
    assert b["label"] == "$12.6K (7% target)"
    b = payyear.bonus("5-10%", (160000, 190000))
    assert (b["low"], b["high"], b["pct"]) == (8000, 19000, "5-10%")


def test_a_bonus_in_dollars_is_a_yearly_figure_and_a_split_payout_is_not_guessed():
    assert payyear.bonus("15K target", None)["low"] == 15000
    b = payyear.bonus("7K twice a year", (180000, 180000))
    assert b["state"] == "not valued" and "each payment or the year" in b["reason"]
    b = payyear.bonus("10% target", None)
    assert b["state"] == "not valued" and "no base" in b["reason"]
    assert payyear.bonus("discretionary", (180000, 180000))["state"] == "not valued"
    assert payyear.bonus(None, (180000, 180000))["label"] == "not given"
    assert payyear.bonus("none", (180000, 180000))["label"] == "none"


def test_a_sign_on_is_one_time_and_apart():
    assert payyear.signon("15K")["low"] == 15000
    assert payyear.signon(None)["label"] == "not given"
    assert payyear.signon("negotiable")["state"] == "not valued"


def test_the_breakdown_adds_base_bonus_and_equity_and_the_sign_on_only_to_the_first_year():
    comp = {"base": "150K", "bonus": "10% target", "equity": "$80K RSUs over 4 years", "signon": "12K"}
    b = payyear.breakdown(comp)
    parts = (b["base"]["low"], b["bonus"]["low"], b["equity"]["annual"], b["signon"]["low"])
    assert parts == (150000, 15000, 20000, 12000)
    assert (b["total"]["low"], b["total"]["high"], b["total"]["mid"]) == (185000, 185000, 185000)
    assert b["total"]["includes"] == ["base", "bonus", "equity"] and b["total"]["left_out"] == []
    assert b["total"]["label"] == "$185K"
    assert b["first_year"]["low"] == 197000 and b["first_year"]["label"] == "$197K"
    assert b["adds"] is True and b["total"]["from_base"] == "base"


def test_a_base_range_gives_a_range_total_and_an_offer_replaces_the_base():
    b = payyear.breakdown({"base": "165-195K", "bonus": "10%", "equity": "40K RSUs over 4 years"})
    assert (b["total"]["low"], b["total"]["high"], b["total"]["mid"]) == (191500, 224500, 208000)
    assert b["total"]["label"] == "$191.5K–$224.5K"
    b = payyear.breakdown({"base": "165-195K", "offered": "190K", "bonus": "10%"})
    assert (b["base"]["from"], b["total"]["low"]) == ("offered", 209000)


def test_a_part_that_cannot_be_valued_is_left_out_of_the_total_and_named():
    b = payyear.breakdown({"base": "180K", "bonus": "10%", "equity": "4000 RSU"})
    assert b["total"]["low"] == 198000
    assert b["total"]["includes"] == ["base", "bonus"]
    assert b["total"]["left_out"] == [{"part": "equity", "reason": "no share price"}]
    assert "equity not valued" in b["total"]["note"]


def test_no_base_means_no_total_and_a_posted_base_stands_in():
    b = payyear.breakdown({"equity": "$80K RSUs over 4 years"})
    assert b["total"] is None and b["first_year"] is None and b["base"]["state"] == "not given"
    b = payyear.breakdown({"equity": "$80K RSUs over 4 years"}, posted=(150000, 170000, "$150K–$170K"))
    assert (b["base"]["from"], b["total"]["low"], b["total"]["high"]) == ("posted", 170000, 190000)


def test_the_total_is_shown_beside_the_base_only_when_a_bonus_or_equity_adds_to_it():
    assert payyear.breakdown({"base": "180K"})["adds"] is False
    # a sign-on is one-time: never in the yearly figure
    assert payyear.breakdown({"base": "180K", "signon": "15K"})["adds"] is False
    assert payyear.breakdown({"base": "180K", "equity": "4000 RSU"})["adds"] is False  # not valued
    assert payyear.breakdown({"base": "180K", "bonus": "10%"})["adds"] is True
    assert payyear.breakdown({})["adds"] is False


def test_a_sign_on_that_cannot_be_read_leaves_the_first_year_out():
    b = payyear.breakdown({"base": "180K", "signon": "negotiable"})
    assert b["total"]["low"] == 180000 and b["first_year"] is None
    assert payyear.breakdown({"base": "180K"})["first_year"]["low"] == 180000  # no sign-on: the same as a year
