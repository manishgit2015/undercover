"""Our rule, which keeps a new version of the claim agent's configuration or rolls it
back. It compares scores on the held-out claims, which the improver never sees."""

from typing import Any

from backend.models import Scores

RULE = (
    "A new version is kept when it meets the objectives, at least one measure improves "
    "by more than its noise, and none gets worse by more than its tolerance. The "
    "measures are the averages of its two evaluations on the held-out set, beside the "
    "current version's. Accuracy and the grade are compared as differences, and cost "
    "and time as parts of the old value."
)
# Each measure's name in a sentence. A higher score is better on the first two, and a
# lower one on the others.
NAMES = {
    "accuracy": "accuracy",
    "grade": "the grade",
    "cost_per_claim": "cost per claim",
    "seconds_per_claim": "time per claim",
}
HIGHER_IS_BETTER = ("accuracy", "grade")
# Scores are averages, so a difference that should be exactly the noise can come out a
# hair over it.
PLACES = 9


def named(measures: list[str]) -> str:
    """The measures' names, for a sentence."""
    names = [NAMES[measure] for measure in measures]
    return " and ".join([", ".join(names[:-1]), names[-1]] if names[1:] else names)


def missing_from(scores: Scores) -> list[str]:
    """The measures a version has no score for."""
    return [name for name in NAMES if getattr(scores, name) is None]


def gain(measure: str, new: float, old: float) -> float:
    """How much better a measure got, or how much worse when it's below zero."""
    if measure in HIGHER_IS_BETTER:
        return round(new - old, PLACES)
    if old == 0:
        return 0.0 if new == 0 else float("-inf")
    return round((old - new) / old, PLACES)


def keep_or_roll_back(
    new: Scores, old: Scores, settings: dict[str, Any]
) -> tuple[bool, str]:
    """Whether to keep a new version, and why, by a round's own settings."""
    if unknown := missing_from(new):
        return False, f"It has no score for {named(unknown)}."
    gains = {name: gain(name, getattr(new, name), getattr(old, name)) for name in NAMES}
    missed = [
        name
        for name, floor in settings["objectives"].items()
        if round(getattr(new, name), PLACES) < floor
    ]
    if missed:
        return False, f"It missed the objective for {named(missed)}."
    worse = [n for n, change in gains.items() if change < -settings["tolerance"][n]]
    if worse:
        return False, f"It got worse on {named(worse)} by more than the tolerance."
    better = [n for n, change in gains.items() if change > settings["noise"][n]]
    if not better:
        return False, "No measure improved by more than the noise."
    return True, f"It improved {named(better)} by more than the noise."
