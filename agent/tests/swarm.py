"""A stand-in for the model behind a swarm of claim agents, which call it at once."""

import re
from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent.tests.test_agent import call


def decide(decision: str = "refer", payout: float = 0) -> list:
    """A claim agent's script that decides its claim."""
    return [
        call("get_claim"),
        call(
            "record_decision",
            decision=decision,
            payout=payout,
            section="Section 3, Trip Delay",
            reason="Covered.",
        ),
    ]


def give_up() -> list:
    """A claim agent's script that ends without a decision."""
    return [call("get_claim"), AIMessage(content="Hmm.")]


class SwarmModel(BaseChatModel):
    """Gives each claim's agent the next reply in that claim's script, or raises it.
    A claim with no script of its own is referred."""

    scripts: dict[str, list] = {}
    prompts: list[tuple[str, list[BaseMessage]]] = []
    on_call: Callable[[str], None] = lambda claim_id: None

    @property
    def _llm_type(self) -> str:
        return "swarm"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        found = re.fullmatch(r"Claim (\S+)", messages[1].text)
        assert found is not None
        claim_id = found[1]
        self.prompts.append((claim_id, messages))
        self.on_call(claim_id)
        reply = self.scripts.setdefault(claim_id, decide()).pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])

    def asked(self, claim_id: str) -> int:
        """How many times a claim's agent called the model."""
        return sum(asked == claim_id for asked, _ in self.prompts)
