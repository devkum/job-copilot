"""What a post says about visa sponsorship. The sentences are the kinds that real posts use."""

import pytest

from jobs.visa import NO, RIGHT_TO_WORK, YES, visa_note


@pytest.mark.parametrize("sentence, says", [
    ("We are unable to offer visa sponsorship.", NO),
    ("We’re not able to sponsor visas for this role.", NO),
    ("Unfortunately we can’t sponsor work visas at the moment.", NO),
    ("We cannot provide sponsorship at this time.", NO),
    ("Visa sponsorship is not offered for this role.", NO),
    ("Sponsorship isn't available.", NO),
    ("No visa sponsorship.", NO),
    ("We are not in a position to offer sponsorship.", NO),
    ("You can work in the UK without the need for sponsorship.", NO),
    ("Must be authorized to work in Canada without future sponsorship needed", NO),
    ("Able to work in the country without requiring visa sponsorship", NO),
    ("We can sponsor visas.", YES),
    ("A relocation package with visa support", YES),
    ("Visa sponsorship", YES),
    ("If you do not have the right to work here, we can offer visa sponsorship.", YES),
    ("Company sponsorship may be available for eligible candidates", YES),
    ("Strong SQL, right to work in UK.", RIGHT_TO_WORK),
    # These are about something else, or say nothing useful.
    ("You will build executive sponsorship across accounts.", None),
    ("Not only executive sponsorship but also technical sponsors.", None),
    ("Work with Visa and Mastercard on card payments.", None),
    ("Plan sponsored conferences and event sponsorship.", None),
    ("B1/B2 visa preferred", None),
    ("Will you now or in the future require visa sponsorship?", None),
    ("All persons hired will be required to verify identity. Your Right to Work: we follow the law.", None),
    ("Strong SQL is required.", None),
])
def test_what_a_sentence_says(sentence, says):
    note = visa_note(f"About us\n- {sentence}\nBenefits")
    assert (note and note.says) == says


def test_a_refusal_wins_and_comes_with_its_own_words():
    note = visa_note("Visa sponsorship is available in Berlin. We cannot sponsor visas for London. Apply now.")
    assert (note.says, note.sentence) == (NO, "We cannot sponsor visas for London.")
