"""Talking to a language model: a local one, a hosted one, or a mock, chosen by a settings file.

Ollama, llama.cpp's server, LM Studio and vLLM serve local models with the chat-completions protocol, and many
providers offer it for hosted ones, so one client covers both. The mock needs no model and no network: the tests
and anyone who runs the project offline use it.

Which model runs is decided by `settings.toml` at the root of the repository (or the file named by the
environment variable REGASSIST_SETTINGS); `settings.example.toml` shows its fields. A settings file never holds a
key: it names the environment variable that does, and that variable can be set in `.env`, which Git ignores.
"""

import json
import os
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_FILE = REPOSITORY_ROOT / "settings.toml"
ENV_FILE = REPOSITORY_ROOT / ".env"


class ModelUnavailable(Exception):
    """The model did not answer: the server is down, too slow, overloaded or out of quota."""


@dataclass
class ChatReply:
    content: str
    finish_reason: str
    input_tokens: int
    output_tokens: int
    seconds: float
    model: str


class ChatModel(Protocol):
    """What the rest of the code needs from a model: messages in, a reply out."""

    name: str

    def complete(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 400) -> ChatReply: ...


class OpenAICompatibleModel:
    """A model behind a chat-completions endpoint, local or at a provider."""

    def __init__(self, base_url: str, model: str, api_key: str = "not-needed", temperature: float | None = 0,
                 reasoning_effort: str | None = None, timeout_seconds: float = 120, structured_output: bool = True):
        import openai  # imported here so that the mock and the tests don't need the library

        self._openai = openai
        self.name = model
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self.structured_output = structured_output
        self.client = openai.OpenAI(base_url=base_url, api_key=api_key, timeout=timeout_seconds)

    def complete(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 400) -> ChatReply:
        openai = self._openai
        options: dict = {"max_tokens": max_tokens}
        # Each setting is sent only when it has a value, so that the server's default applies otherwise.
        if self.temperature is not None:
            options["temperature"] = self.temperature
        if self.reasoning_effort:
            options["reasoning_effort"] = self.reasoning_effort
        if schema is not None and self.structured_output:
            options["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": schema.get("title", "answer"), "schema": schema, "strict": True},
            }
        start = time.perf_counter()
        try:
            response = self.client.chat.completions.create(model=self.name, messages=messages, **options)
        except (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError) as error:
            # The client has already retried these twice. A wrong model name or a wrong key raise other errors:
            # they are not outages but mistakes in the settings, the same for every message, so they stop the run.
            raise ModelUnavailable(f"{type(error).__name__}: {error}") from error
        choice = response.choices[0]
        return ChatReply(
            content=choice.message.content or "",
            finish_reason=choice.finish_reason or "",
            input_tokens=response.usage.prompt_tokens if response.usage else 0,
            output_tokens=response.usage.completion_tokens if response.usage else 0,
            seconds=time.perf_counter() - start,
            model=response.model or self.name,
        )


# The fixed answers of the mock, by the title of the schema the caller asks for. Each one is valid against its
# schema (a test checks it), so that the code around the model can be run end to end without one.
MOCK_REPLIES: dict[str, dict] = {
    "MessageFields": {
        "category": "sittings",
        "language": "es",
        "question": "¿Cuántas convocatorias tiene un módulo?",
        "norms_named": [],
        "instruction_attempt": False,
    },
    "ArticleClaims": {
        "articles": [
            {"norm": "RD 659/2023", "article": "125",
             "claim": "Establece el número de convocatorias de los módulos profesionales."},
        ],
    },
}


class MockModel:
    """A stand-in for a model: instant, free and repeatable, with a fixed valid answer for each kind of request."""

    def __init__(self, replies: dict[str, dict] | None = None, name: str = "mock"):
        self.name = name
        self.replies = MOCK_REPLIES if replies is None else replies
        self.calls: list[list[dict]] = []

    def complete(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 400) -> ChatReply:
        self.calls.append(messages)
        title = (schema or {}).get("title", "")
        content = json.dumps(self.replies[title], ensure_ascii=False) if title in self.replies else "Respuesta fija."
        return ChatReply(content=content, finish_reason="stop", input_tokens=0, output_tokens=0, seconds=0.0,
                         model=self.name)


class ScriptedModel:
    """A stand-in for tests: it returns prepared replies in order, and remembers what it was sent.

    A reply that is an exception is raised instead of returned, to imitate a model that doesn't answer. A reply
    that is a ChatReply is returned as it is, to imitate, for example, an answer cut at the token limit.
    """

    def __init__(self, replies: list[str | ChatReply | Exception], name: str = "scripted"):
        self.name = name
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def complete(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 400) -> ChatReply:
        self.calls.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, ChatReply):
            return reply
        return ChatReply(content=reply, finish_reason="stop", input_tokens=0, output_tokens=0, seconds=0.0,
                         model=self.name)


class FunctionModel:
    """A stand-in whose reply is computed from the messages by a function."""

    def __init__(self, respond: Callable[[list[dict]], str], name: str = "function"):
        self.name = name
        self.respond = respond

    def complete(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 400) -> ChatReply:
        return ChatReply(content=self.respond(messages), finish_reason="stop", input_tokens=0, output_tokens=0,
                         seconds=0.0, model=self.name)


# --- Settings ---------------------------------------------------------------------------------------------------

DEFAULT_SETTINGS = {"use": "mock"}


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """KEY=value lines of a .env file; blank lines and lines starting with # are skipped."""
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def load_settings(path: Path | None = None) -> dict:
    """The settings file as a dict. Without a file, the mock: the project runs before anyone configures a model."""
    path = path or Path(os.environ.get("REGASSIST_SETTINGS", SETTINGS_FILE))
    if not path.exists():
        return dict(DEFAULT_SETTINGS)
    return tomllib.loads(path.read_text(encoding="utf-8"))


def resolve_api_key(profile: dict, env_file: Path = ENV_FILE) -> str:
    """The key named by the profile's api_key_env, from the environment or from .env; 'not-needed' if none."""
    variable = profile.get("api_key_env")
    if not variable:
        return "not-needed"
    key = os.environ.get(variable) or read_env_file(env_file).get(variable)
    if not key:
        raise ValueError(f"the settings ask for a key in {variable}, but it is not set in the environment or in .env")
    return key


def make_model(settings: dict | None = None, use: str | None = None, env_file: Path = ENV_FILE) -> ChatModel:
    """The model the settings choose: `use` names a profile, "mock" or a table of the settings with its fields.

    `use` overrides the settings' own choice, so that a notebook can run the same messages with two profiles.
    """
    settings = load_settings() if settings is None else settings
    use = use or settings.get("use", "mock")
    if use == "mock":
        return MockModel()
    if use not in settings:
        raise ValueError(f"the settings choose {use!r}, but have no [{use}] table")
    profile = settings[use]
    return OpenAICompatibleModel(
        base_url=profile["base_url"],
        model=profile["model"],
        api_key=resolve_api_key(profile, env_file),
        temperature=profile.get("temperature"),  # absent: the server's default
        reasoning_effort=profile.get("reasoning_effort"),
        timeout_seconds=profile.get("timeout_seconds", 120),
        structured_output=profile.get("structured_output", True),
    )
