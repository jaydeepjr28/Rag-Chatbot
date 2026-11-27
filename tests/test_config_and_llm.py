"""Tests for settings loading and GeminiClient wrapper."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
import pytest

from app.config import load_settings
from app.llm.gemini import GeminiClient


def test_load_settings_reads_dotenv_without_overriding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'GEMINI_API_KEY="from-dotenv"\n'
        "GEMINI_MODEL=gemini-2.5-flash\n"
        "PORT=9090\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.0-flash")
    monkeypatch.delenv("PORT", raising=False)

    settings = load_settings(env_file)
    assert settings.gemini_api_key == "from-dotenv"
    assert settings.gemini_model == "gemini-2.0-flash"
    assert settings.port == 9090


async def test_gemini_client_missing_api_key_raises_on_call() -> None:
    client = GeminiClient(api_key="")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY is not set"):
        await client.complete("sys", [], "hi")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY is not set"):
        await client.generate_embedding("hi")


async def test_gemini_client_complete_formats_messages() -> None:
    client = GeminiClient(api_key="")
    mock_chat = MagicMock()
    mock_chat.ainvoke = AsyncMock(return_value=AIMessage(content="42"))
    client.chat_model = mock_chat

    history = [HumanMessage(content="prev q"), AIMessage(content="prev a")]
    reply = await client.complete("system rule", history, "what is the answer?")

    assert reply == "42"
    sent_messages = mock_chat.ainvoke.call_args.args[0]
    assert sent_messages == [
        SystemMessage(content="system rule"),
        HumanMessage(content="prev q"),
        AIMessage(content="prev a"),
        HumanMessage(content="what is the answer?"),
    ]
