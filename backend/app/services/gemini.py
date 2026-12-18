
import os

import httpx
from fastapi import HTTPException
from google import genai
from google.genai import errors
from google.genai._interactions_errors import APIError as InteractionsAPIError
from google.genai._interactions_errors import APITimeoutError


# The pinned Interactions SDK uses a separate hierarchy from genai.errors.
GEMINI_TIMEOUT_ERRORS = (APITimeoutError, httpx.TimeoutException)
GEMINI_REQUEST_ERRORS = (InteractionsAPIError, errors.APIError, httpx.HTTPError)
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
GEMINI_TIMEOUT_SECONDS = 10


class GeminiService:
    """Gemini client for the Airline Ticketing AI Agent."""

    def __init__(self) -> None:
        api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL") or GEMINI_DEFAULT_MODEL

        if not api_key:
            raise HTTPException(
                status_code=503,
                detail="Gemini is not configured. Set GEMINI_API_KEY.",
            )

        self.client = genai.Client(
            api_key=api_key,
            http_options={
                "api_version": "v1",
                "timeout": GEMINI_TIMEOUT_SECONDS * 1000,
                "retry_options": {"attempts": 1},
            },
        )

    def generate_response(self, prompt: str) -> str:
        if not prompt or not prompt.strip():
            raise HTTPException(
                status_code=422,
                detail="Prompt cannot be empty.",
            )

        try:
            response = self.client.interactions.create(
                model=self.model,
                input=prompt,
                store=False,
                automatic_continuation=False,
            )

            output = response.output_text

            if not output:
                raise HTTPException(
                    status_code=502,
                    detail="Gemini returned an empty response.",
                )

            return output

        except GEMINI_TIMEOUT_ERRORS as exc:
            raise HTTPException(504, "Gemini took too long to respond. Please try again.") from exc
        except GEMINI_REQUEST_ERRORS as exc:
            raise HTTPException(
                status_code=502,
                detail="Gemini service request failed. Please try again.",
            ) from exc

    def close(self) -> None:
        self.client.close()
