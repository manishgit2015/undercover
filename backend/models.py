"""The shapes of the backend's requests and responses."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "left_for_handler"
]
DecisionKind = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message", "read"]
TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]
RunStatus = Literal["running", "finished", "stopped"]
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
Count = Annotated[int, Field(ge=0, le=LARGEST_ID)]
# A model call costs a small part of a cent, so its cost isn't rounded.
ModelCost = Annotated[float, Field(ge=0, le=MOST_DOLLARS, allow_inf_nan=False)]
Seconds = Annotated[float, Field(ge=0, le=LARGEST_ID, allow_inf_nan=False)]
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


class Instructions(BaseModel):
    queue: str
    claim: str


class Todo(BaseModel):
    content: Words
    status: TodoStatus


class Run(BaseModel):
    run_id: int
    started_at: str
    cap: int
    model: str
    status: RunStatus
    summary: str | None
    finished_at: str | None
    todos: list[Todo]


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


class SignOffRequest(BaseModel):
    handler_id: Words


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


class StartRunRequest(BaseModel):
    cap: int = Field(ge=1, le=MOST, description="The most claims the run may start")
    model: Words


class TodosRequest(BaseModel):
    todos: list[Todo]


class FinishRunRequest(BaseModel):
    summary: Words = Field(description="A short summary for the handlers")
