
import os
import httpx

from fastapi import HTTPException
from google import genai
from google.genai import errors


class GeminiService:
    """Gemini client for the Airline Ticketing AI Agent."""

    def __init__(self) -> None:
        api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

        if not api_key:
            raise HTTPException(
                status_code=503,
                detail="Gemini is not configured. Set GEMINI_API_KEY.",
            )

        self.client = genai.Client(api_key=api_key, http_options={"timeout": 20_000})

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
            )

            output = response.output_text

            if not output:
                raise HTTPException(
                    status_code=502,
                    detail="Gemini returned an empty response.",
                )

            return output

        except (errors.APIError, httpx.HTTPError) as exc:
            raise HTTPException(
                status_code=502,
                detail="Gemini service request failed. Please try again.",
            ) from exc

    def close(self) -> None:
        self.client.close()
