from pydantic import BaseModel


class TranscriptionResponse(BaseModel):
    text: str
    language: str
    duration_seconds: float


class TranslationRequest(BaseModel):
    text: str
    source_language: str
    target_language: str


class TranslationResponse(BaseModel):
    translated_text: str
    source_language: str
    target_language: str
    provider: str
