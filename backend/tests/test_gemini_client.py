"""Unit tests for GeminiAIClient and the get_ai_client factory."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai import errors, types

from app.clients.ai_client import (
    AIAuthError,
    AIQuotaError,
    DefinitionRequest,
    InsightRequest,
    get_ai_client,
)
from app.clients.claude_client import ClaudeAIClient
from app.clients.gemini_client import GeminiAIClient, _normalize_finish_reason


def _make_gemini_settings(**overrides):
    defaults = {
        "ai_provider": "gemini",
        "anthropic_api_key": "",
        "gemini_api_key": "test-gemini-key",
        "gemini_model": "gemini-3.5-flash-lite",
        "gemini_summary_model": "gemini-2.5-flash-lite",
        "max_tokens_insights": 2000,
        "max_tokens_definition": 1000,
        "max_tokens_chat": 3000,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_client(**setting_overrides) -> GeminiAIClient:
    settings = _make_gemini_settings(**setting_overrides)
    with (
        patch("app.clients.gemini_client.get_settings", return_value=settings),
        patch("app.clients.gemini_client.genai.Client") as mock_genai,
    ):
        mock_instance = MagicMock()
        mock_instance.aio.models.generate_content = AsyncMock()
        mock_instance.aio.models.generate_content_stream = AsyncMock()
        mock_genai.return_value = mock_instance
        return GeminiAIClient()


class TestGetAIClientFactory:
    def test_returns_claude_by_default(self):
        settings = _make_gemini_settings(ai_provider="anthropic", anthropic_api_key="sk-test")
        with (
            patch("app.clients.ai_client.get_settings", return_value=settings),
            patch("app.clients.claude_client.get_settings", return_value=settings),
        ):
            client = get_ai_client()
        assert isinstance(client, ClaudeAIClient)

    def test_returns_gemini_when_configured(self):
        settings = _make_gemini_settings(ai_provider="gemini")
        with (
            patch("app.clients.ai_client.get_settings", return_value=settings),
            patch("app.clients.gemini_client.get_settings", return_value=settings),
            patch("app.clients.gemini_client.genai.Client"),
        ):
            client = get_ai_client()
        assert isinstance(client, GeminiAIClient)

    def test_raises_for_unknown_provider(self):
        settings = _make_gemini_settings(ai_provider="unknown")
        with (
            patch("app.clients.ai_client.get_settings", return_value=settings),
            pytest.raises(ValueError, match="Unsupported AI provider"),
        ):
            get_ai_client()


class TestHelpers:
    def test_normalize_finish_reason(self):
        assert _normalize_finish_reason(None) is None
        assert _normalize_finish_reason(types.FinishReason.MAX_TOKENS) == "max_tokens"
        assert _normalize_finish_reason(types.FinishReason.STOP) == "end_turn"
        assert _normalize_finish_reason(types.FinishReason.SAFETY) == "safety"

    def test_build_contents_maps_roles(self):
        client = _make_client()
        history = [
            SimpleNamespace(role="user", content="Hello"),
            SimpleNamespace(role="assistant", content="Hi there"),
        ]
        contents = client._build_contents("Tell me about John 3:16", history)
        assert [c.role for c in contents] == ["user", "model", "user"]
        assert contents[-1].parts[0].text == "Tell me about John 3:16"


class TestGeminiGeneration:
    async def test_generate_insights_parses_sections(self):
        client = _make_client()
        client.client.aio.models.generate_content.return_value = SimpleNamespace(
            text=(
                "HISTORICAL_CONTEXT:\nFirst century Judea.\n"
                "THEOLOGICAL_SIGNIFICANCE:\nGod's love for the world.\n"
                "PRACTICAL_APPLICATION:\nLive generously."
            )
        )
        result = await client.generate_insights(
            InsightRequest(passage_text="For God so loved the world...", passage_reference="John 3:16")
        )
        assert result is not None
        assert result.historical_context == "First century Judea."
        assert result.theological_significance == "God's love for the world."
        assert result.practical_application == "Live generously."

    async def test_generate_definition_parses_sections(self):
        client = _make_client()
        client.client.aio.models.generate_content.return_value = SimpleNamespace(
            text=(
                "DEFINITION:\nSelf-giving love.\n"
                "BIBLICAL_USAGE:\nUsed widely in the NT.\n"
                "ORIGINAL_LANGUAGE:\nGreek: agape."
            )
        )
        result = await client.generate_definition(
            DefinitionRequest(word="love", verse_text="For God so loved...", passage_reference="John 3:16")
        )
        assert result is not None
        assert result.definition == "Self-giving love."
        assert result.biblical_usage == "Used widely in the NT."
        assert result.original_language == "Greek: agape."

    async def test_generate_chat_response_stream_yields_chunks_and_stop_reason(self):
        client = _make_client()

        async def fake_stream():
            yield SimpleNamespace(
                text="Part 1 ",
                candidates=[SimpleNamespace(finish_reason=None)],
            )
            yield SimpleNamespace(
                text="Part 2",
                candidates=[SimpleNamespace(finish_reason=types.FinishReason.MAX_TOKENS)],
            )

        client.client.aio.models.generate_content_stream.return_value = fake_stream()

        items = [
            item
            async for item in client.generate_chat_response_stream(
                user_message="Explain this",
                passage_text="In the beginning...",
                passage_reference="Genesis 1:1",
                insight_context={},
                chat_history=[],
            )
        ]
        assert items == [("Part 1 ", None), ("Part 2", None), ("", "max_tokens")]

    @pytest.mark.parametrize(
        ("code", "expected_exc"),
        [
            (401, AIAuthError),
            (403, AIAuthError),
            (429, AIQuotaError),
        ],
    )
    async def test_stream_translates_api_errors(self, code, expected_exc):
        client = _make_client()
        client.client.aio.models.generate_content_stream.side_effect = errors.APIError(
            code, {"error": {"message": "boom"}}
        )

        with pytest.raises(expected_exc):
            async for _ in client.generate_chat_response_stream(
                user_message="Explain this",
                passage_text="In the beginning...",
                passage_reference="Genesis 1:1",
                insight_context={},
                chat_history=[],
            ):
                pass

    async def test_summaries_use_summary_model(self):
        client = _make_client(gemini_summary_model="gemini-2.5-flash-lite")
        client.client.aio.models.generate_content.return_value = SimpleNamespace(text="Concise summary.")

        rag_summary = await client.generate_conversation_summary("User: Hi\nAssistant: Hello")
        trunc_summary = await client.generate_truncation_summary("User: Hi\nAssistant: Hello")

        assert rag_summary == "Concise summary."
        assert trunc_summary == "Concise summary."
        calls = client.client.aio.models.generate_content.await_args_list
        assert all(c.kwargs["model"] == "gemini-2.5-flash-lite" for c in calls)
