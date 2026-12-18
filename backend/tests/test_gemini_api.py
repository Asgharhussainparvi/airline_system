
import pytest
from fastapi import HTTPException

from app.services import gemini


class FakeInteractions:
    def create(self, **kwargs):
        assert kwargs["model"] == "gemini-test-model"
        assert kwargs["input"] == "Test prompt"
        assert kwargs["store"] is False
        assert kwargs["automatic_continuation"] is False

        class Response:
            output_text = "Gemini test successful."

        return Response()


class FakeClient:
    def __init__(self, api_key, http_options):
        assert http_options == {
            "api_version": "v1", "timeout": 10_000, "retry_options": {"attempts": 1},
        }
        assert api_key == "test-api-key"
        self.interactions = FakeInteractions()

    def close(self):
        pass


def test_gemini_service_success(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    monkeypatch.setattr(gemini.genai, "Client", FakeClient)

    service = gemini.GeminiService()

    result = service.generate_response("Test prompt")

    assert result == "Gemini test successful."

    service.close()


def test_gemini_service_rejects_empty_prompt(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(gemini.genai, "Client", FakeClient)

    service = gemini.GeminiService()
    assert service.model == "gemini-3.5-flash-lite"

    with pytest.raises(HTTPException) as exc_info:
        service.generate_response("   ")

    assert exc_info.value.status_code == 422

    service.close()


def test_gemini_service_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(HTTPException) as exc_info:
        gemini.GeminiService()

    assert exc_info.value.status_code == 503
