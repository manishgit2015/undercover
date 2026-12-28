"""The shapes of the backend's requests and responses."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "left_for_handler"
]
DecisionKind = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message", "read"]
RunStatus = Literal["running", "finished", "stopped"]
# The claims our handlers have labelled: the queue's, and the ones held out of it.
ClaimSet = Literal["evaluation", "held_out"]
# Where a round has got to. It waits for a handler in the two that say so.
Stage = Literal[
    "first_evaluations",
    "improving",
    "change_waiting",
    "evaluating",
    "recipe_waiting",
    "finished",
    "stopped",
]
ProposalKind = Literal["change", "recipe"]
Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]
LineKind = Literal[
    "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
]

# Far more than any claim could hold, so the sums stay finite and can be stored.
MOST_DOLLARS = 10_000_000
MOST = 10_000
# The largest whole number Postgres keeps in an integer column.
LARGEST_ID = 2**31 - 1
# The most claim agents that may work at once.
MOST_AGENTS = 25


def storable(text: str) -> str:
    """Refuse a NUL character, which Postgres can't store."""
    if "\0" in text:
        raise ValueError("Text can't hold a NUL character")
    return text


def to_cents(amount: float) -> float:
    """Round an amount to the cent, before anything is checked or stored."""
    return round(amount, 2)


Id = Annotated[str, AfterValidator(storable)]
Words = Annotated[str, Field(min_length=1), AfterValidator(storable)]
Agents = Annotated[int, Field(ge=1, le=MOST_AGENTS)]
Count = Annotated[int, Field(ge=0, le=LARGEST_ID)]
# A model call costs a small part of a cent, so its cost isn't rounded.
ModelCost = Annotated[float, Field(ge=0, le=MOST_DOLLARS, allow_inf_nan=False)]
Seconds = Annotated[float, Field(ge=0, le=LARGEST_ID, allow_inf_nan=False)]
Share = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Letter = Literal["F", "C", "B", "A"]
# The judge's grades run from 0 for an F to 3 for an A.
GradeScore = Annotated[float, Field(ge=0, le=3, allow_inf_nan=False)]
# A part of an earlier value, up to ten times it.
Part = Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)]
Dollars = Annotated[
    float,
    Field(ge=0, le=MOST_DOLLARS, allow_inf_nan=False),
    AfterValidator(to_cents),
]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: DecisionKind
    payout: float
    section: str
    reason: str
    decided_at: str


class SignOff(BaseModel):
    signed_off_by: str
    signed_off_at: str


class Payment(BaseModel):
    amount: float
    paid_at: str
    signed_off_by: str | None
    signed_off_at: str | None


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    submitted_on: str
    status: Status
    decision: DecisionKind | None
    payout: float | None


class ClaimRecord(BaseModel):
    """A claim as the customer sent it in."""

    claim_id: str
    policy_id: str
    customer_id: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]


class Claim(ClaimRecord):
    run_id: int | None = Field(description="Set on a copy, which belongs to one run")
    customer_name: str
    status: Status
    thread_id: str | None
    failures: int
    failure: str | None
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    can_approve_over_limit: bool


class HandlerRecord(Handler):
    """A handler as the database keeps them. Their email address, which finds them
    when they sign in, is in no response."""

    email: str


class Step(BaseModel):
    step_id: int
    thread_id: str
    kind: StepKind
    content: str
    created_at: str


class Work(BaseModel):
    work_id: int
    claim_id: str
    run_id: int | None
    thread_id: str
    started_at: str
    seconds: float | None


class ModelCall(BaseModel):
    call_id: int
    work_id: int
    input_tokens: int
    output_tokens: int
    cost: float | None
    seconds: float


class Configuration(BaseModel):
    """What the claim agent is built from, and nothing about how well it did."""

    version: int
    instructions: str
    model: str
    reasoning_effort: str


class ConfigurationVersion(Configuration):
    """A version with where it came from and what became of it."""

    reason: str
    based_on: int | None
    round_id: int | None = Field(description="The round that proposed it, or null")
    approved_by: str | None
    approved_at: str | None
    kept: bool | None = Field(description="Null until our rule decides")
    current: bool


class Recipe(BaseModel):
    """A version of what the improver follows."""

    version: int
    recipe: str
    reason: str
    round_id: int | None
    approved_by: str | None
    approved_at: str | None


class DiffLine(BaseModel):
    kind: Literal["same", "added", "removed", "gap"]
    text: str
    old_line: int | None
    new_line: int | None


class RecipeDiff(BaseModel):
    based_on: int
    lines: list[DiffLine]


class ConfigurationDiff(RecipeDiff):
    model_before: str
    model_after: str
    reasoning_effort_before: str
    reasoning_effort_after: str


class AllowedModel(BaseModel):
    """A model the claim agent may use. Prices are in dollars per million tokens."""

    model: str
    reasoning_efforts: list[str]
    input_price: float
    output_price: float


class Objectives(BaseModel):
    """The least a version may score on the held-out claims."""

    accuracy: Share
    grade: GradeScore


class Margins(BaseModel):
    """How far each measure may move. The accuracy and the grade are differences, and
    the cost and the time are parts of the old value, so 0.15 is 15%."""

    accuracy: Share
    grade: GradeScore
    cost_per_claim: Part
    seconds_per_claim: Part


class Settings(BaseModel):
    """What a handler who can sign off over the limit may change."""

    payout_approval_limit: Dollars
    objectives: Objectives
    noise: Margins = Field(description="How far a measure must improve to count")
    tolerance: Margins = Field(description="How far a measure may get worse")
    spending_limit: Dollars = Field(description="The most a round may spend")
    agents: Agents = Field(description="Claim agents at once in a round")


class SettingsRecord(Settings):
    settings_id: int
    changed_by: str | None = Field(description="Null for the settings we started with")
    changed_at: str | None


class PlatformSettings(BaseModel):
    current: SettingsRecord
    earlier: list[SettingsRecord]
    models: list[AllowedModel]


class Run(BaseModel):
    """What a dispatch and an evaluation have in common."""

    run_id: int
    agents: int
    version: int = Field(description="Of the claim agent's configuration")
    model: str
    reasoning_effort: str
    status: RunStatus
    started_at: str
    finished_at: str | None
    seconds: float | None


class RunClaim(BaseModel):
    """Where one of a run's claims stands, with what its work in the run cost."""

    claim_id: str
    customer_name: str
    status: Status
    decision: DecisionKind | None
    payout: float | None
    failures: int
    cost: float | None
    tokens: int | None
    seconds: float | None


class HeldPayout(BaseModel):
    claim_id: str
    payout: float


class RunSummary(BaseModel):
    """What became of a run's claims."""

    approved: int
    declined: int
    referred: int
    waiting_for_sign_off: list[HeldPayout]
    left_for_handler: list[str]
    in_progress: list[str]
    waiting: list[str]


class Dispatch(Run):
    claims: list[RunClaim]
    cost: float | None
    summary: RunSummary


class Label(BaseModel):
    """What the product keeps of a handler's decision, to score and grade the agent
    with."""

    claim_id: str
    decision: DecisionKind
    payout: float
    reason: str
    reference: str
    tiny: bool


class CreatedEvaluation(Run):
    round_id: int | None = Field(description="The round that asked for it, or null")
    claim_ids: list[str]


class Grade(BaseModel):
    """How well the agent explained a decision, against the handler's reason. The two
    checks are how likely it is that they're true."""

    score: float = Field(description="From 0 for an F to 3 for an A")
    letter: Letter
    same_grounds: float
    same_section: float


class JudgedGrade(Grade):
    cost: float | None


class Measures(BaseModel):
    """How well an evaluation went, over every one of its claims."""

    decision_accuracy: float
    accuracy: float
    mistake_cost: float
    straight_through: float
    grade: float | None = Field(description="Null when no claim was graded")
    cost_per_claim: float | None
    seconds_per_claim: float | None


class EvaluationSummary(Run):
    round_id: int | None = Field(description="The round that asked for it, or null")
    claim_set: ClaimSet
    tiny: bool
    cost: float | None = Field(description="Of the claim agents' model calls")
    judge_cost: float | None
    measures: Measures | None


class EvaluationClaim(RunClaim):
    """One of an evaluation's copies, with the handler's decision on the original."""

    source_id: str
    reason: str | None
    handler_decision: DecisionKind
    handler_payout: float
    decision_right: bool
    right: bool
    mistake_cost: float
    grade: Grade | None = Field(description="Null when it wasn't graded")


class Evaluation(EvaluationSummary):
    claims: list[EvaluationClaim]


class Scores(BaseModel):
    """A version's averages over the whole-set evaluations that rounds ran on it."""

    accuracy: float
    grade: float | None
    cost_per_claim: float | None
    seconds_per_claim: float | None


class VersionScores(BaseModel):
    """A version's scores on each set, or null where no round has run one."""

    version: int
    evaluation: Scores | None
    held_out: Scores | None


class AgentAnswer(BaseModel):
    decision: DecisionKind | None
    payout: float | None
    reason: str | None
    section: str | None


class HandlerAnswer(BaseModel):
    decision: DecisionKind
    payout: float
    reason: str
    reference: str


class ComparedClaim(BaseModel):
    """The agent's answer on a claim beside the handler's, for the improver."""

    claim_id: str
    summary: str
    agent: AgentAnswer
    handler: HandlerAnswer
    judge: Grade | None


class Mistakes(BaseModel):
    wrong: list[ComparedClaim]
    explained_least_well: list[ComparedClaim] = Field(
        description="The right answers with the lowest grades"
    )


class EarlierRound(BaseModel):
    """What an earlier round tried, for the improver."""

    round_id: int
    recipe_version: int
    version: int | None
    model: str | None
    reasoning_effort: str | None
    reason: str | None
    kept: bool | None
    why: str | None
    held_out_before: Scores | None
    held_out_after: Scores | None
    rejections: list[str] = Field(description="Why handlers turned proposals down")


class SetScores(BaseModel):
    evaluation: Scores | None
    held_out: Scores | None


class Results(BaseModel):
    """What the improver works from. Of the held-out set it holds only the scores."""

    current_version: int
    instructions: str
    model: str
    reasoning_effort: str
    scores: SetScores
    evaluation_set: Mistakes
    earlier_rounds: list[EarlierRound]
    objectives_on_the_held_out_set: Objectives
    noise: Margins
    tolerance: Margins
    rule: str
    budget_left: float
    models_allowed: list[AllowedModel]


class ProposalSummary(BaseModel):
    proposal_id: int
    round_id: int
    kind: ProposalKind
    reason: str
    proposed_at: str
    approved: bool | None = Field(description="Null until a handler decides")
    decided_by: str | None
    decided_at: str | None
    rejection: str | None


class Proposal(ProposalSummary):
    """A proposal with what it changes, in one of the two diffs."""

    change: ConfigurationDiff | None
    recipe: RecipeDiff | None


class RoundEvaluation(BaseModel):
    run_id: int
    version: int
    claim_set: ClaimSet
    status: RunStatus


class RoundCost(BaseModel):
    """What a round has cost so far, in dollars."""

    improver: float
    evaluations: float
    judge: float
    total: float


class Round(BaseModel):
    round_id: int
    thread_id: str
    stage: Stage
    settings: SettingsRecord
    recipe_version: int = Field(description="The recipe it followed")
    started_from: int = Field(description="The version that was current")
    planned: int = Field(description="How many evaluations its stage runs")
    evaluations: list[RoundEvaluation]
    proposals: list[ProposalSummary]
    version: int | None = Field(description="The version it tried")
    new_recipe: int | None
    before: Scores | None = Field(description="On the held-out set")
    after: Scores | None
    kept: bool | None
    why: str | None
    cost: RoundCost
    started_by: str
    started_at: str
    stopped_by: str | None
    ended_at: str | None
    ended_why: str | None = Field(description="Why it was stopped")


class SectionRef(BaseModel):
    document: str
    number: int
    title: str


class Section(SectionRef):
    text: str


class PayoutStep(BaseModel):
    step: str
    amount: float


class Payout(BaseModel):
    calculation: list[PayoutStep]
    payout: float
    needs_sign_off: bool


class StartRequest(BaseModel):
    thread_id: Words


class StepRequest(BaseModel):
    kind: StepKind
    content: Words


class DecisionRequest(BaseModel):
    decision: DecisionKind
    payout: Dollars = Field(description="In US dollars, 0 for a decline or referral")
    section: Words = Field(description="The section of the policy wording relied on")
    reason: Words = Field(description="Two or three sentences explaining the decision")

    @model_validator(mode="after")
    def check_payout(self) -> Self:
        """An approval pays something, and a decline or referral pays nothing."""
        if self.decision == "approve" and self.payout == 0:
            raise ValueError("An approval needs a payout above zero")
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("A decline or a referral has a payout of zero")
        return self


class CoveredLine(BaseModel):
    description: Words
    amount: Dollars = Field(description="The total claimed for the line")
    quantity: int = Field(
        ge=1,
        le=MOST,
        description="How many separate items it holds, counted at the same price each",
    )
    kind: LineKind
    nights: int = Field(ge=0, le=MOST, description="For a hotel, or 0")
    hours: float = Field(
        ge=0,
        le=MOST,
        allow_inf_nan=False,
        description="For meals without receipts, or 0",
    )

    @model_validator(mode="after")
    def check_length(self) -> Self:
        """A line limited by time needs its length, or its limit would be $0."""
        if self.kind == "hotel" and not self.nights:
            raise ValueError("A hotel needs its number of nights")
        if self.kind == "meals_without_receipts" and not self.hours:
            raise ValueError("Meals without receipts need the delay's hours")
        return self


class PayoutRequest(BaseModel):
    benefit: Benefit
    lines: list[CoveredLine] = Field(min_length=1)
    paid_by_others: Dollars = Field(
        description="What others have paid or refunded for the same loss"
    )


class PaymentRequest(BaseModel):
    amount: Dollars = Field(gt=0, description="The approved payout in US dollars")


class FailRequest(BaseModel):
    reason: Words = Field(description="What went wrong")


class StartWorkRequest(BaseModel):
    run_id: Annotated[int, Field(ge=1, le=LARGEST_ID)] | None = Field(
        description="The run that asked for the work, or null"
    )


class ModelCallRequest(BaseModel):
    input_tokens: Count
    output_tokens: Count
    cost: ModelCost | None = Field(description="In US dollars, or null if not reported")
    seconds: Seconds = Field(description="The time the work has taken so far")


class FinishWorkRequest(BaseModel):
    seconds: Seconds = Field(description="The time the work took")


class StartDispatchRequest(BaseModel):
    agents: Agents = Field(description="The most claim agents at once")


class StartEvaluationRequest(StartDispatchRequest):
    claim_set: ClaimSet
    tiny: bool = Field(description="Only the set's five tiny claims")


class RunClaimsRequest(BaseModel):
    claim_ids: list[Id] = Field(max_length=MOST)


class CreateRoundRequest(BaseModel):
    handler_id: Id = Field(description="The handler who started it")
    thread_id: Words


class ReasonRequest(BaseModel):
    reason: Words


class ChangeRequest(ReasonRequest):
    instructions: Words
    model: Words
    reasoning_effort: Words


class RecipeRequest(ReasonRequest):
    recipe: Words


class DecideProposalRequest(BaseModel):
    approved: bool
    reason: Words | None = Field(description="Why it's rejected, or null")

    @model_validator(mode="after")
    def check_reason(self) -> Self:
        """A rejection says why, because the improver works from it."""
        if self.approved == bool(self.reason and self.reason.strip()):
            raise ValueError("A rejection needs a reason, and an approval has none")
        return self


class RecordDecisionRequest(DecideProposalRequest):
    handler_id: Id


class PlannedEvaluations(BaseModel):
    """The sets a round evaluates its version on next, or why it can't."""

    claim_sets: list[ClaimSet]
    refused: str | None


class RoundEvaluationRequest(BaseModel):
    claim_set: ClaimSet


class RoundScores(BaseModel):
    """What a round's evaluations showed, and the verdict on a new version."""

    kept: bool | None
    why: str | None
    current_version: int
    held_out_before: Scores | None
    held_out_after: Scores | None
    evaluation_after: Scores | None


class ImproverCallRequest(BaseModel):
    input_tokens: Count
    output_tokens: Count
    cost: ModelCost | None = Field(description="In US dollars, or null if not reported")


class ImproverCall(ImproverCallRequest):
    call_id: int
    round_id: int
