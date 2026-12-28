"""Our rule, on scores worked out by hand, with the settings our team started with."""

import pytest

from backend.models import Scores
from backend.rule import keep_or_roll_back
from backend.tests.test_settings import FIRST

OLD = {
    "accuracy": 0.7,
    "grade": 2.0,
    "cost_per_claim": 0.002,
    "seconds_per_claim": 20.0,
}


def judge(settings=FIRST, old=OLD, **new):
    """What the rule says of a version that differs from the old one as given."""
    return keep_or_roll_back(
        Scores.model_validate(old | new), Scores.model_validate(old), settings
    )


def test_a_better_version_is_kept():
    # Two more right in ten, for half as much again: more than the noise of a tenth,
    # and within the tolerance of twice the cost.
    assert judge(accuracy=0.9, cost_per_claim=0.003) == (
        True,
        "It improved accuracy by more than the noise.",
    )


def test_a_version_that_gives_up_accuracy_for_cost_is_rolled_back():
    assert judge(accuracy=0.59, cost_per_claim=0.001, grade=2.5)[0] is False
    assert judge(accuracy=0.61, old=OLD | {"accuracy": 0.8}, cost_per_claim=0.001) == (
        False,
        "It got worse on accuracy by more than the tolerance.",
    )


# Each measure at exactly the noise, then just past it.
@pytest.mark.parametrize(
    ("measure", "exactly", "past", "name"),
    [
        ("accuracy", 0.8, 0.8001, "accuracy"),
        ("grade", 2.15, 2.1501, "the grade"),
        ("cost_per_claim", 0.0017, 0.001699, "cost per claim"),
        ("seconds_per_claim", 17.0, 16.99, "time per claim"),
    ],
)
def test_an_improvement_has_to_be_more_than_the_noise(measure, exactly, past, name):
    assert judge(**{measure: exactly}) == (
        False,
        "No measure improved by more than the noise.",
    )
    assert judge(**{measure: past}) == (
        True,
        f"It improved {name} by more than the noise.",
    )


# Each measure at exactly the tolerance, then just past it, beside one that's better.
@pytest.mark.parametrize(
    ("measure", "exactly", "past", "name"),
    [
        ("accuracy", 0.6, 0.5999, "accuracy"),
        ("grade", 1.85, 1.8499, "the grade"),
        ("cost_per_claim", 0.004, 0.004001, "cost per claim"),
        ("seconds_per_claim", 25.0, 25.01, "time per claim"),
    ],
)
def test_a_loss_can_be_as_much_as_the_tolerance(measure, exactly, past, name):
    better = {"cost_per_claim": 0.001, "seconds_per_claim": 10.0}
    better.pop(measure, None)
    settings = FIRST | {"objectives": {"accuracy": 0, "grade": 0}}
    assert judge(settings, **better, **{measure: exactly})[0] is True
    assert judge(settings, **better, **{measure: past}) == (
        False,
        f"It got worse on {name} by more than the tolerance.",
    )


def test_a_version_has_to_meet_the_objectives():
    low = OLD | {"accuracy": 0.4, "grade": 0.7}
    assert judge(old=low, accuracy=0.6, grade=1.0)[0] is True  # exactly both
    assert judge(old=low, accuracy=0.5999, grade=1.5) == (
        False,
        "It missed the objective for accuracy.",
    )
    assert judge(old=low, cost_per_claim=0.001) == (
        False,
        "It missed the objective for accuracy and the grade.",
    )


def test_a_version_without_a_score_is_rolled_back():
    assert judge(accuracy=1.0, grade=None) == (
        False,
        "It has no score for the grade.",
    )
    assert judge(grade=None, cost_per_claim=None, seconds_per_claim=None) == (
        False,
        "It has no score for the grade, cost per claim and time per claim.",
    )


def test_a_free_model_is_never_worse_on_cost_than_another():
    free = OLD | {"cost_per_claim": 0.0}
    assert judge(old=free, accuracy=0.9)[0] is True
    assert judge(old=free, accuracy=0.9, cost_per_claim=0.001)[0] is False
