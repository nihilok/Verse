import logging
from collections.abc import AsyncGenerator

from google import genai
from google.genai import errors, types

from app.clients.ai_client import (
    AIAuthError,
    AIClient,
    AIQuotaError,
    DefinitionRequest,
    DefinitionResponse,
    InsightRequest,
    InsightResponse,
    parse_definition,
    parse_insights,
)
from app.core.config import get_settings
from app.prompts import (
    build_chat_system_prompt,
    build_definition_prompt,
    build_insights_prompt,
    build_standalone_chat_system_prompt,
)

logger = logging.getLogger(__name__)


def _normalize_finish_reason(finish_reason: types.FinishReason | str | None) -> str | None:
    """Map Gemini finish reasons to the stop_reason strings expected by ChatService."""
    if finish_reason is None:
        return None
    name = finish_reason.name if hasattr(finish_reason, "name") else str(finish_reason)
    if name == "MAX_TOKENS":
        return "max_tokens"
    if name == "STOP":
        return "end_turn"
    return name.lower()


def _raise_for_api_error(exc: errors.APIError) -> None:
    """Translate Gemini API errors into provider-agnostic exceptions."""
    if exc.code in (401, 403):
        raise AIAuthError(str(exc)) from exc
    if exc.code == 429:
        raise AIQuotaError(str(exc)) from exc
    raise exc


class GeminiAIClient(AIClient):
    """Implementation of AIClient using Google's Gemini API (google-genai SDK)."""

    API_TIMEOUT_SECONDS = 30.0

    MAX_PASSAGE_TEXT_LENGTH = 2000
    MAX_REFERENCE_LENGTH = 200
    MAX_CONTEXT_LENGTH = 1000

    def __init__(self):
        settings = get_settings()
        self.model_name = settings.gemini_model
        self.summary_model_name = settings.gemini_summary_model
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(self.API_TIMEOUT_SECONDS * 1000)),
        )
        self.MAX_TOKENS_INSIGHTS = settings.max_tokens_insights
        self.MAX_TOKENS_DEFINITION = settings.max_tokens_definition
        self.MAX_TOKENS_CHAT = settings.max_tokens_chat

    def _build_contents(self, user_message: str, chat_history: list) -> list[types.Content]:
        """Build Gemini Content list from chat history and current user message."""
        contents: list[types.Content] = []
        for msg in chat_history:
            role = "model" if msg.role == "assistant" else "user"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg.content)]))
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))
        return contents

    def _truncate_passage(self, passage_text: str, passage_reference: str) -> tuple[str, str]:
        truncated_passage = passage_text[: self.MAX_PASSAGE_TEXT_LENGTH] + (
            "..." if len(passage_text) > self.MAX_PASSAGE_TEXT_LENGTH else ""
        )
        truncated_reference = passage_reference[: self.MAX_REFERENCE_LENGTH]
        return truncated_passage, truncated_reference

    async def generate_insights(self, request: InsightRequest) -> InsightResponse | None:
        """Generate insights for a Bible passage using Gemini."""
        try:
            prompt = build_insights_prompt(
                passage_reference=request.passage_reference,
                passage_text=request.passage_text,
            )

            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(max_output_tokens=self.MAX_TOKENS_INSIGHTS),
            )

            insights = parse_insights(response.text or "")
            return InsightResponse(
                historical_context=insights.get("historical_context", ""),
                theological_significance=insights.get("theological_significance", ""),
                practical_application=insights.get("practical_application", ""),
            )
        except Exception as e:
            logger.error(f"Error generating insights with Gemini: {e}", exc_info=True)
            return None

    async def generate_definition(self, request: DefinitionRequest) -> DefinitionResponse | None:
        """Generate a definition for a word in context using Gemini."""
        try:
            prompt = build_definition_prompt(
                word=request.word,
                passage_reference=request.passage_reference,
                verse_text=request.verse_text,
            )

            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(max_output_tokens=self.MAX_TOKENS_DEFINITION),
            )

            definition_parts = parse_definition(response.text or "")
            return DefinitionResponse(
                definition=definition_parts.get("definition", ""),
                biblical_usage=definition_parts.get("biblical_usage", ""),
                original_language=definition_parts.get("original_language", ""),
            )
        except Exception as e:
            logger.error(f"Error generating definition with Gemini: {e}", exc_info=True)
            return None

    async def generate_chat_response(
        self,
        user_message: str,
        passage_text: str,
        passage_reference: str,
        insight_context: dict,
        chat_history: list,
        rag_context: str = "",
    ) -> str | None:
        """Generate a chat response using Gemini with conversation context."""
        try:
            truncated_passage, truncated_reference = self._truncate_passage(passage_text, passage_reference)
            system_prompt = build_chat_system_prompt(
                passage_reference=truncated_reference,
                passage_text=truncated_passage,
                historical_context=insight_context.get("historical_context", ""),
                theological_significance=insight_context.get("theological_significance", ""),
                practical_application=insight_context.get("practical_application", ""),
                rag_context=rag_context,
                max_context_length=self.MAX_CONTEXT_LENGTH,
            )
            contents = self._build_contents(user_message, chat_history)

            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=self.MAX_TOKENS_CHAT,
                ),
            )
            return response.text
        except Exception as e:
            logger.error(f"Error generating chat response with Gemini: {e}", exc_info=True)
            return None

    async def generate_standalone_chat_response(
        self,
        user_message: str,
        passage_text: str | None = None,
        passage_reference: str | None = None,
        chat_history: list | None = None,
        rag_context: str = "",
    ) -> str | None:
        """Generate a chat response for standalone chats using Gemini."""
        if chat_history is None:
            chat_history = []

        try:
            truncated_passage = None
            truncated_reference = None
            if passage_text and passage_reference:
                truncated_passage, truncated_reference = self._truncate_passage(
                    passage_text, passage_reference
                )

            system_prompt = build_standalone_chat_system_prompt(
                passage_reference=truncated_reference,
                passage_text=truncated_passage,
                rag_context=rag_context,
            )
            contents = self._build_contents(user_message, chat_history)

            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=self.MAX_TOKENS_CHAT,
                ),
            )
            return response.text
        except Exception as e:
            logger.error(f"Error generating standalone chat response with Gemini: {e}", exc_info=True)
            return None

    async def _stream_chat(
        self,
        system_prompt: str,
        contents: list[types.Content],
    ) -> AsyncGenerator[tuple[str, str | None]]:
        """Stream chunks from Gemini and normalize the final finish reason."""
        stop_reason: str | None = None
        stream = await self.client.aio.models.generate_content_stream(
            model=self.model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=self.MAX_TOKENS_CHAT,
            ),
        )
        async for chunk in stream:
            if chunk.text:
                yield (chunk.text, None)
            if chunk.candidates:
                candidate_reason = chunk.candidates[0].finish_reason
                if candidate_reason is not None:
                    stop_reason = _normalize_finish_reason(candidate_reason)

        yield ("", stop_reason)

    async def generate_chat_response_stream(
        self,
        user_message: str,
        passage_text: str,
        passage_reference: str,
        insight_context: dict,
        chat_history: list,
        rag_context: str = "",
        conversation_summary: str = "",
    ) -> AsyncGenerator[tuple[str, str | None]]:
        """Generate a streaming chat response using Gemini."""
        try:
            truncated_passage, truncated_reference = self._truncate_passage(passage_text, passage_reference)
            system_prompt = build_chat_system_prompt(
                passage_reference=truncated_reference,
                passage_text=truncated_passage,
                historical_context=insight_context.get("historical_context", ""),
                theological_significance=insight_context.get("theological_significance", ""),
                practical_application=insight_context.get("practical_application", ""),
                rag_context=rag_context,
                max_context_length=self.MAX_CONTEXT_LENGTH,
                conversation_summary=conversation_summary,
            )
            contents = self._build_contents(user_message, chat_history)

            async for item in self._stream_chat(system_prompt, contents):
                yield item
        except errors.APIError as e:
            logger.error(f"Gemini API error during streaming chat: {e}", exc_info=True)
            _raise_for_api_error(e)
        except Exception as e:
            logger.error(f"Error generating streaming chat response with Gemini: {e}", exc_info=True)
            raise

    async def generate_standalone_chat_response_stream(
        self,
        user_message: str,
        passage_text: str | None = None,
        passage_reference: str | None = None,
        chat_history: list | None = None,
        rag_context: str = "",
        conversation_summary: str = "",
    ) -> AsyncGenerator[tuple[str, str | None]]:
        """Generate a streaming chat response for standalone chats using Gemini."""
        if chat_history is None:
            chat_history = []

        try:
            truncated_passage = None
            truncated_reference = None
            if passage_text and passage_reference:
                truncated_passage, truncated_reference = self._truncate_passage(
                    passage_text, passage_reference
                )

            system_prompt = build_standalone_chat_system_prompt(
                passage_reference=truncated_reference,
                passage_text=truncated_passage,
                rag_context=rag_context,
                conversation_summary=conversation_summary,
            )
            contents = self._build_contents(user_message, chat_history)

            async for item in self._stream_chat(system_prompt, contents):
                yield item
        except errors.APIError as e:
            logger.error(f"Gemini API error during standalone streaming chat: {e}", exc_info=True)
            _raise_for_api_error(e)
        except Exception as e:
            logger.error(
                f"Error generating standalone streaming chat response with Gemini: {e}",
                exc_info=True,
            )
            raise

    async def generate_conversation_summary(self, conversation_text: str) -> str | None:
        """Generate a concise 1-2 sentence summary of a conversation."""
        try:
            system_prompt = (
                "You are a helpful assistant that creates concise summaries of conversations. "
                "Summarize the following conversation in 1-2 sentences, focusing on the main "
                "topics discussed."
            )
            response = await self.client.aio.models.generate_content(
                model=self.summary_model_name,
                contents=f"Summarize this conversation:\n\n{conversation_text}",
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=100,
                ),
            )
            if response.text:
                return response.text.strip()
            logger.warning("Empty response from Gemini for summary generation")
            return None
        except Exception as e:
            logger.error(f"Error generating conversation summary with Gemini: {e}", exc_info=True)
            return None

    async def generate_truncation_summary(self, conversation_text: str) -> str | None:
        """Generate a detailed summary of a conversation for context truncation."""
        try:
            system_prompt = (
                "You are a helpful assistant that creates detailed summaries of Bible study conversations. "
                "Summarize the following conversation comprehensively, capturing the key questions asked, "
                "passages discussed, insights shared, and conclusions reached. Be thorough — this summary "
                "will replace the full conversation history as context."
            )
            response = await self.client.aio.models.generate_content(
                model=self.summary_model_name,
                contents=f"Summarize this conversation:\n\n{conversation_text}",
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=500,
                ),
            )
            if response.text:
                return response.text.strip()
            logger.warning("Empty response from Gemini for truncation summary generation")
            return None
        except Exception as e:
            logger.error(f"Error generating truncation summary with Gemini: {e}", exc_info=True)
            return None
