"""The fact checks: planted false numbers and tools must be caught, and true ones let through."""

import pytest

from career.checks import check_wording, mentions, new_numbers, new_skills, numbers_in


@pytest.mark.parametrize("text, expected", [
    ("grew 50–60% week on week", ["50%", "60%"]),
    ("a $1B target, or 1 billion", ["1b"]),
    ("1,200 orders", ["1200"]),
    ("trained three analysts", ["3"]),
    ("about 2.50 lakhs", ["2.5lakh"]),
    ("one of the teams", []),
])
def test_numbers_are_read_in_a_standard_form(text, expected):
    assert numbers_in(text) == expected


@pytest.mark.parametrize("wording, source, caught", [
    ("Cut delays by 20%", "Cut delays", ["20%"]),
    ("Cut delays by 20%", "Worked with 20 stores", ["20%"]),        # same digits, different claim
    ("Reached $1B in sales", "Reached $1M in sales", ["1b"]),
    ("Trained 3 analysts", "Trained three analysts", []),
    ("Saved 5 hours", "Went from 5 hours to 1", []),
])
def test_invented_numbers_are_caught(wording, source, caught):
    assert new_numbers(wording, source) == caught


def test_invented_tools_are_caught():
    known = ["SQL", "Tableau", "Power BI"]
    assert new_skills("Built Tableau and SQL reports", "Built SQL reports", known) == ["Tableau"]
    assert check_wording("Built SQL reports", "Built SQL reports", known) == ""


def test_tools_the_app_has_never_heard_of_are_caught():
    assert "Tableau" in check_wording("Mentored analysts on SQL and Tableau.", "Mentored analysts on SQL", [])
    assert "BigQuery" in check_wording("Moved reports to BigQuery's tables.", "Moved reports", ["SQL"])
    assert check_wording("Built SQL reports. Trained the team.", "SQL reports, trained team", []) == ""


def test_skill_names_match_whole_words_only():
    assert mentions("SQL", "SQL queries") and mentions("power bi", "a Power BI report")
    assert not mentions("SQL", "MySQL") and not mentions("R", "Reporting")
    assert mentions("C++", "wrote C++ code") and not mentions("", "anything")
