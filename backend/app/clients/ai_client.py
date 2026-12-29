from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator

from pydantic import BaseModel

from app.core.config import get_settings


class AIAuthError(Exception):
    """Raised when the configured AI provider rejects credentials."""


class AIQuotaError(Exception):
    """Raised when the configured AI provider reports insufficient credits or quota."""


class InsightRequest(BaseModel):
    """Model for insight request."""

    passage_text: str
    passage_reference: str


class InsightResponse(BaseModel):
    """Model for AI-generated insights."""

    historical_context: str
    theological_significance: str
    practical_application: str


class DefinitionRequest(BaseModel):
    """Model for definition request."""

    word: str
    verse_text: str  # The full verse text with the word marked
    passage_reference: str  # e.g., "John 3:16"


class DefinitionResponse(BaseModel):
    """Model for AI-generated word definition."""

    definition: str
    biblical_usage: str
    original_language: str


def parse_insights(content: str) -> dict[str, str]:
    """Parse structured insight response using section markers."""
    insights = {
        "historical_context": "",
        "theological_significance": "",
        "practical_application": "",
    }

    parts = content.split("HISTORICAL_CONTEXT:")
    if len(parts) > 1:
        remaining = parts[1]
        theo_parts = remaining.split("THEOLOGICAL_SIGNIFICANCE:")
        if len(theo_parts) > 1:
            insights["historical_context"] = theo_parts[0].strip()
            remaining = theo_parts[1]

            prac_parts = remaining.split("PRACTICAL_APPLICATION:")
            if len(prac_parts) > 1:
                insights["theological_significance"] = prac_parts[0].strip()
                insights["practical_application"] = prac_parts[1].strip()
            else:
                insights["theological_significance"] = remaining.strip()

    return insights


def parse_definition(content: str) -> dict[str, str]:
    """Parse structured definition response using section markers."""
    definition_parts = {
        "definition": "",
        "biblical_usage": "",
        "original_language": "",
    }

    parts = content.split("DEFINITION:")
    if len(parts) > 1:
        remaining = parts[1]
        usage_parts = remaining.split("BIBLICAL_USAGE:")
        if len(usage_parts) > 1:
            definition_parts["definition"] = usage_parts[0].strip()
            remaining = usage_parts[1]

            lang_parts = remaining.split("ORIGINAL_LANGUAGE:")
            if len(lang_parts) > 1:
                definition_parts["biblical_usage"] = lang_parts[0].strip()
                definition_parts["original_language"] = lang_parts[1].strip()
            else:
                definition_parts["biblical_usage"] = remaining.strip()

    return definition_parts


class AIClient(ABC):
    """Abstract base class for AI insight and chat providers."""

    @abstractmethod
    async def generate_insights(self, request: InsightRequest) -> InsightResponse | None:
        """Generate insights for a Bible passage."""
        pass

    @abstractmethod
    async def generate_definition(self, request: DefinitionRequest) -> DefinitionResponse | None:
        """Generate a definition for a word in context."""
        pass

    @abstractmethod
    async def generate_chat_response(
        self,
        user_message: str,
        passage_text: str,
        passage_reference: str,
        insight_context: dict,
        chat_history: list,
        rag_context: str = "",
    ) -> str | None:
        """Generate a chat response with conversation context."""
        pass

    @abstractmethod
    async def generate_standalone_chat_response(
        self,
        user_message: str,
        passage_text: str | None = None,
        passage_reference: str | None = None,
        chat_history: list | None = None,
        rag_context: str = "",
    ) -> str | None:
        """Generate a chat response for standalone chats (not linked to insights)."""
        pass

    @abstractmethod
    def generate_chat_response_stream(
        self,
        user_message: str,
        passage_text: str,
        passage_reference: str,
        insight_context: dict,
        chat_history: list,
        rag_context: str = "",
        conversation_summary: str = "",
    ) -> AsyncGenerator[tuple[str, str | None]]:
        """Generate a streaming chat response with conversation context."""
        pass

    @abstractmethod
    def generate_standalone_chat_response_stream(
        self,
        user_message: str,
        passage_text: str | None = None,
        passage_reference: str | None = None,
        chat_history: list | None = None,
        rag_context: str = "",
        conversation_summary: str = "",
    ) -> AsyncGenerator[tuple[str, str | None]]:
        """Generate a streaming chat response for standalone chats."""
        pass

    @abstractmethod
    async def generate_conversation_summary(self, conversation_text: str) -> str | None:
        """Generate a concise 1-2 sentence summary of a conversation."""
        pass

    @abstractmethod
    async def generate_truncation_summary(self, conversation_text: str) -> str | None:
        """Generate a detailed summary of a conversation for context truncation."""
        pass


def get_ai_client() -> AIClient:
    """Instantiate the configured AI client provider."""
    provider = get_settings().ai_provider.strip().lower()
    if provider == "anthropic":
        from app.clients.claude_client import ClaudeAIClient

        return ClaudeAIClient()
    if provider == "gemini":
        from app.clients.gemini_client import GeminiAIClient

        return GeminiAIClient()
    raise ValueError(f"Unsupported AI provider: {provider!r}. Expected 'anthropic' or 'gemini'.")
