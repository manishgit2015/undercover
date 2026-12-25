"""UnderCover's payout rules for an approved claim.

The rules come from section 10 of the policy wording, and sections 6, 7 and 10
of the claims manual.
"""

from math import ceil, inf
from typing import Any, NamedTuple

from backend.models import (
    Benefit,
    CoveredLine,
    Payout,
    PayoutRequest,
    PayoutStep,
    Policy,
)

# Cash is paid up to this in all (section 5 of the wording).
CASH_LIMIT = 100.0
# A night's hotel is paid up to this for a room, with a room for every two
# travelers (section 7 of the manual).
HOTEL_NIGHT_LIMIT = 350.0
TRAVELERS_PER_ROOM = 2

TRIP_COST_BENEFITS = ("trip_cancellation", "trip_interruption")
# The plan's maximum for each benefit, where its name differs from the benefit's.
MAXIMUMS = {"trip_interruption": "trip_cancellation_max"}


class Terms(NamedTuple):
    """The amounts the rules use, from data/company.json and data/plans.json."""

    plans: dict[str, Any]
    meal_allowance: float
    approval_limit: float

    def plan(self, policy: Policy) -> dict[str, Any]:
        """The limits of the policy's plan."""
        return next(p for p in self.plans["plans"] if p["plan"] == policy.plan)

    def electronics_limit(self, policy: Policy) -> float:
        """The most paid for one electronic item, raised by Electronics Plus."""
        if "electronics_plus" in policy.add_ons:
            return next(
                add_on["electronics_per_item_limit"]
                for add_on in self.plans["add_ons"]
                if add_on["add_on"] == "electronics_plus"
            )
        return self.plan(policy)["per_item_limit"]


def step(description: str, amount: float) -> PayoutStep:
    """One line of the calculation, rounded to the cent."""
    return PayoutStep(step=description, amount=round(amount, 2))


def line_limit(line: CoveredLine, policy: Policy, terms: Terms) -> float:
    """The most paid for one line, or infinity when it has no limit of its own."""
    travelers = len(policy.travelers)
    match line.kind:
        case "item":
            return terms.plan(policy)["per_item_limit"] * line.quantity
        case "electronics":
            return terms.electronics_limit(policy) * line.quantity
        case "hotel":
            rooms = ceil(travelers / TRAVELERS_PER_ROOM)
            return HOTEL_NIGHT_LIMIT * rooms * line.nights
        case "meals_without_receipts":
            return terms.meal_allowance * travelers * ceil(line.hours / 24)
        case _:
            return inf


def eligible(line: CoveredLine, policy: Policy, terms: Terms) -> PayoutStep:
    """The amount claimed for one line, or its limit if that is lower."""
    limit = line_limit(line, policy, terms)
    if line.amount > limit:
        return step(f"{line.description}, limited to ${limit:,.2f}", limit)
    return step(line.description, line.amount)


def benefit_maximum(benefit: Benefit, policy: Policy, terms: Terms) -> float:
    """The most the plan pays for a benefit. Trip Cancellation and Interruption
    are also capped at the trip cost."""
    maximum = terms.plan(policy)[MAXIMUMS.get(benefit, f"{benefit}_max")]
    if benefit in TRIP_COST_BENEFITS:
        return min(maximum, policy.trip.trip_cost)
    return maximum


def work_out_payout(request: PayoutRequest, policy: Policy, terms: Terms) -> Payout:
    """Work out the payout, in the order of section 10 of the wording: what is
    eligible, less what others paid, less the deductible, up to the maximum."""
    calculation = [
        eligible(line, policy, terms) for line in request.lines if line.kind != "cash"
    ]
    cash = sum(line.amount for line in request.lines if line.kind == "cash")
    if cash:
        calculation.append(
            step(f"Cash, up to ${CASH_LIMIT:,.0f} in all", min(cash, CASH_LIMIT))
        )
    total = sum(entry.amount for entry in calculation)

    if request.paid_by_others:
        calculation.append(
            step("Less what others have paid or refunded", -request.paid_by_others)
        )
        total -= request.paid_by_others

    if request.benefit in terms.plans["deductible_applies_to"] and total > 0:
        deductible = min(terms.plan(policy)["deductible"], total)
        if deductible:
            calculation.append(step("Less the deductible", -deductible))
            total -= deductible

    maximum = benefit_maximum(request.benefit, policy, terms)
    if total > maximum:
        calculation.append(
            step(
                f"Less the amount over the maximum of ${maximum:,.0f}", maximum - total
            )
        )
        total = maximum

    if total < 0:
        calculation.append(step("Nothing is left to pay", -total))
        total = 0.0

    payout = round(total, 2)
    return Payout(
        calculation=calculation,
        payout=payout,
        needs_sign_off=payout > terms.approval_limit,
    )
