"""The judge: a decision model that grades the agent's explanations against the
handlers' reasons. Every call to it is made here, through OpenRouter."""

import logging
import os
import time
from collections.abc import Mapping
from functools import cache
from queue import Empty, SimpleQueue
from threading import Thread
from typing import Any

from openrouter import OpenRouter

from backend.configurations import only_model
from backend.models import JudgedGrade, Letter

logger = logging.getLogger(__name__)

JEV = "typesafe/jev-1.13"
# Where the judge answers, unless UNDERCOVER_JUDGE names another address.
JUDGE_URL = os.getenv("UNDERCOVER_JUDGE") or "https://openrouter.ai"
# A call is given up on when nothing has arrived for this long.
CALL_SECONDS = 10
# And all of them after this long, because an answer that trickles in never reaches
# the limit on a call. The agent's service waits 30 seconds for a run to finish.
ALL_SECONDS = 15

# Jev numbers the grades by their place in the list, so F is 0 and A is 3.
RUBRIC: dict[Letter, str] = {
    "F": "different grounds from the handler's reason, or it contradicts the "
    "handler's reason",
    "C": "partly the same as the handler's reason: one of the handler's grounds or the "
    "section is missing, or it adds a ground the handler did not give",
    "B": "the same grounds and the same section of the policy wording as the "
    "handler's reason",
    "A": "the same grounds and section as the handler's reason, and clearly better "
    "expressed: clearer for the customer, with the section and the figures, shorter, "
    "and no jargon",
}
LETTERS = list(RUBRIC)
QUESTIONS = {
    "grade": {
        "type": "score",
        "instructions": "An expert claims handler decided a travel insurance claim and "
        "gave `handler.reason`, resting on `handler.reference`. Grade how well "
        "`agent.reason`, resting on `agent.section`, explains the same decision.",
        "criteria": [f"{letter}: {text}" for letter, text in RUBRIC.items()],
    },
    "same_grounds": {
        "type": "noul",
        "instructions": "`agent.reason` gives the same main grounds for the decision "
        "as `handler.reason`",
    },
    "same_section": {
        "type": "noul",
        "instructions": "`agent.section` refers to the same section of the policy "
        "wording as `handler.reference`",
    },
}

# An explanation beside the handler's: "handler" with their decision, reason and
# reference, and "agent" with its decision, reason and section.
State = dict[str, dict[str, str]]


@cache
def openrouter() -> OpenRouter:
    """The one client, which ignores an address set on it, so each call has its own."""
    return OpenRouter(api_key=os.environ["OPENROUTER_API_KEY"])


def ask(state: State) -> JudgedGrade:
    """Ask the judge for one grade. The letter is the most likely one, which isn't
    always the nearest to the score."""
    response: Any = openrouter().alpha.decisions.create(
        model=JEV,
        state=state,
        questions=QUESTIONS,
        server_url=JUDGE_URL,
        timeout_ms=CALL_SECONDS * 1000,
        retries=None,
    )
    answers = response.answers
    probabilities = answers["grade"].probabilities
    return JudgedGrade(
        score=answers["grade"].score,
        letter=LETTERS[int(max(probabilities, key=probabilities.get))],
        same_grounds=answers["same_grounds"].noul,
        same_section=answers["same_section"].noul,
        cost=response.usage.cost,
    )


def grade(states: Mapping[str, State]) -> dict[str, JudgedGrade]:
    """Grade each claim's explanation, all at once. One that can't be graded in time
    is left out. The judge isn't called when MODEL_NAME is set, for free use."""
    if not states or only_model():
        return {}
    answers: SimpleQueue[tuple[str, JudgedGrade | None]] = SimpleQueue()

    def work(claim_id: str, state: State) -> None:
        try:
            answers.put((claim_id, ask(state)))
        except Exception as error:  # no failure of the judge's fails an evaluation
            # Not the error itself, which could quote the handler's reason.
            logger.warning("%s wasn't graded: %s", claim_id, type(error).__name__)
            answers.put((claim_id, None))

    # Daemons, so that a call that never ends can't keep the backend from stopping.
    for item in states.items():
        Thread(target=work, args=item, daemon=True).start()
    graded = {}
    deadline = time.monotonic() + ALL_SECONDS
    for _ in states:
        try:
            claim_id, answer = answers.get(timeout=max(0, deadline - time.monotonic()))
        except Empty:
            logger.warning("The judge took too long, so some claims aren't graded")
            break
        if answer:
            graded[claim_id] = answer
    return graded
