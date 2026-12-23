"""The one AI interface every feature of this app uses.

A feature asks for a quality level, never for a model name. The answer says
which provider and model produced it and whether it is live. Until a real
provider is registered, the sample provider answers: it calls no AI, and its
output is always marked as a sample.

The shape follows the shared provider core of the CRM project: quality levels
`hizli`, `dengeli`, `guclu`; the response carries the label of the key that was
used, never the key itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from cronbi_chat.ai.cekirdek import uretim

QUALITY_LEVELS = ("hizli", "dengeli", "guclu")
SAMPLE_PROVIDER = "sample"
SAMPLE_MODEL = "rule-based"


@dataclass(frozen=True)
class AIRequest:
	quality: str
	purpose: str
	messages: list[dict]
	tools: list[dict] = field(default_factory=list)

	def __post_init__(self):
		if self.quality not in QUALITY_LEVELS:
			raise ValueError(f"Unknown quality level: {self.quality}")
		if not self.messages:
			raise ValueError("A request needs at least one message.")


@dataclass(frozen=True)
class AIResponse:
	text: str
	provider: str
	model: str
	live: bool
	key_label: str = ""
	# Why the rules answered instead of a model. Empty for a live answer. One of the shared core's reason codes.
	fallback: str = ""
	tool_calls: list[dict] = field(default_factory=list)
	usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})


class Provider(Protocol):
	def complete(self, request: AIRequest) -> AIResponse: ...


class SampleProvider:
	"""Rule-based stand-in. It keeps the first line and the last two lines of the
	last user message. It is not AI and never says it is."""

	def __init__(self, fallback: str = ""):
		self.fallback = fallback

	def complete(self, request: AIRequest) -> AIResponse:
		user_texts = [m.get("content") or "" for m in request.messages if m.get("role") == "user"]
		lines = [line.strip() for line in (user_texts[-1] if user_texts else "").splitlines() if line.strip()]
		kept = lines if len(lines) <= 3 else [lines[0], *lines[-2:]]
		return AIResponse(text="\n".join(kept), provider=SAMPLE_PROVIDER, model=SAMPLE_MODEL, live=False, fallback=self.fallback)


_registered: Provider | None = None


def register_provider(provider: Provider | None) -> None:
	"""Called by the adapter of the shared provider core once it is installed."""
	global _registered
	_registered = provider


def get_provider() -> Provider:
	"""A registered provider, else the site's key pool, else the labelled sample."""
	if _registered:
		return _registered
	from cronbi_chat.ai import pool

	provider, fallback = pool.provider_for_site()
	return provider or SampleProvider(fallback=fallback)


def production_label(response: AIResponse) -> dict:
	"""Who produced the answer: `kural` (rules) or `model`. The same two values as the CRM product.

	A rule-based answer that stands in for a model also says why, as a code and one plain sentence.
	"""
	if response.live:
		return uretim.model_etiketi()
	return uretim.kural_etiketi(response.fallback or None)


def output_label(response: AIResponse) -> str:
	"""The label every screen shows next to the output. Translated by the caller."""
	return "AI output" if response.live else "Sample output"
