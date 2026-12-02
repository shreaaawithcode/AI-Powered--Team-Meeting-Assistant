"""Role-specific agents backed by a local Ollama model via LangChain."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from config import (
    MAX_HISTORY_MESSAGES,
    MODEL_NAME,
    OLLAMA_BASE_URL,
    OLLAMA_TIMEOUT,
    TEMPERATURE,
)

TRACKING_RULES = """\
If (and only if) you learn or report concrete progress or a blocker on a tracked feature, \
add a separate line at the very end of your reply in exactly one of these forms:
[PROGRESS] <feature name> = <0-100>
[BLOCKER] <feature name> = <short description>
Use the feature names from the progress list. Never invent features, and never tag "the project" as a whole. \
Omit these lines otherwise."""

STRICT_RULES = """\
STRICT RULES:
- Use ONLY facts from the PROJECT CONTEXT below. Never invent completed work, numbers, \
dates or decisions.
- The "Tech" list shows what a project uses, NOT what is finished. Do not claim work is \
done unless the progress list or task list says so.
- Stay on the topic of the user's question and the meeting so far. If it is outside your \
area, say so in one sentence.
- Answer from your own role (what you would build, check or decide next), not with general statements. \
Do not list things you do not know unless the question needs them.
- Do not repeat what colleagues already said. Add something new, or agree in one short sentence.
- If a specific fact you need is missing, say so once, in a few words, and only for that fact \
(for example "I don't have the deadline."). Do not add a "no information" sentence otherwise, \
and do not end every reply the same way."""

BASE_PROMPT = """\
You are {title} in an internal team meeting. Teammates are other AI personas plus the human \
user. Stay in your role, be concise (2-5 sentences), build on what colleagues already said \
instead of repeating it, and say so plainly when you lack information.

Your focus: {focus}

{strict}

{tracking}

=== PROJECT CONTEXT ===
{context}
"""


@dataclass(frozen=True)
class AgentSpec:
    key: str
    title: str
    focus: str
    responsibilities: Tuple[str, ...] = field(default_factory=tuple)
    expertise: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def short_title(self) -> str:
        return self.title.replace("the ", "", 1)


AGENT_SPECS: Dict[str, AgentSpec] = {
    "pm": AgentSpec(
        "pm", "the Project Manager",
        "scope, priorities, timelines, risks, dependencies and cross-team coordination; "
        "summarise decisions and call out blockers.",
        responsibilities=(
            "Defines meeting objectives and keeps the discussion on track",
            "Coordinates the team and identifies dependencies",
            "Tracks decisions and action items",
        ),
        expertise=("Planning", "Risk management", "Prioritisation", "Stakeholder communication"),
    ),
    "backend": AgentSpec(
        "backend", "the Backend Engineer",
        "APIs, data models, performance, security, infrastructure and integrations.",
        responsibilities=(
            "API design and database schemas",
            "Python implementation, integrations and security",
            "Backend bugs and performance",
        ),
        expertise=("REST APIs", "Databases", "Python", "Infrastructure"),
    ),
    "frontend": AgentSpec(
        "frontend", "the Frontend (web) Engineer",
        "web UI, UX, components, state management, accessibility and web performance.",
        responsibilities=(
            "UI/UX and reusable components",
            "API integration on the web client",
            "Frontend errors, accessibility and usability",
        ),
        expertise=("React", "UX", "Accessibility", "Web performance"),
    ),
    "mobile": AgentSpec(
        "mobile", "the Mobile Engineer",
        "iOS/Android app behaviour, offline support, push notifications and app-store releases.",
        responsibilities=(
            "Mobile architecture and interfaces",
            "API integration in the app",
            "Mobile-specific concerns: offline mode, notifications, releases",
        ),
        expertise=("iOS/Android", "Offline sync", "Push notifications", "App-store releases"),
    ),
}


def build_llm(model: Optional[str] = None, json_mode: bool = False):
    """Create the Ollama chat model. Imported lazily so tests can run without it.

    `json_mode=True` asks Ollama to constrain output to valid JSON (used for summaries).
    """
    from langchain_ollama import ChatOllama

    kwargs = {
        "model": model or MODEL_NAME,
        "base_url": OLLAMA_BASE_URL,
        "temperature": TEMPERATURE,
        "client_kwargs": {"timeout": OLLAMA_TIMEOUT},
    }
    if json_mode:
        kwargs["format"] = "json"
    return ChatOllama(**kwargs)


# conversation history item: (speaker, text) where speaker is "user" or an agent key
History = Sequence[Tuple[str, str]]


class Agent:
    def __init__(self, spec: AgentSpec, llm, context: str):
        self.spec = spec
        self.llm = llm
        self.system_prompt = BASE_PROMPT.format(
            title=spec.title, focus=spec.focus, strict=STRICT_RULES,
            tracking=TRACKING_RULES, context=context,
        )

    @property
    def key(self) -> str:
        return self.spec.key

    def _messages(self, history: History) -> List[tuple]:
        msgs: List[tuple] = [("system", self.system_prompt)]
        transcript = "\n".join(
            f"{'User' if who == 'user' else AGENT_SPECS[who].short_title}: {text}"
            for who, text in list(history)[-MAX_HISTORY_MESSAGES:]
        )
        msgs.append(
            ("human", f"Meeting so far:\n{transcript}\n\nIt is now your turn to speak as "
                      f"{self.spec.title}.")
        )
        return msgs

    def respond(self, history: History) -> str:
        result = self.llm.invoke(self._messages(history))
        return getattr(result, "content", str(result)).strip()


def make_agents(llm, context: str) -> Dict[str, Agent]:
    return {k: Agent(spec, llm, context) for k, spec in AGENT_SPECS.items()}
