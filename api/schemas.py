"""Typed request and response schemas for the local frontend API."""

from typing import Any, Literal
import re

from pydantic import BaseModel, Field


class ProfileCreate(BaseModel):
    target_career: Literal["AI Engineer", "Data Scientist", "Data Analyst"]
    current_skills: list[str] = Field(default_factory=list, max_length=80)
    experience_level: Literal["beginner", "intermediate", "advanced"]


class ProfileUpdate(BaseModel):
    target_career: Literal["AI Engineer", "Data Scientist", "Data Analyst"] | None = None
    current_skills: list[str] | None = Field(default=None, max_length=80)
    experience_level: Literal["beginner", "intermediate", "advanced"] | None = None


class ProgressUpdate(BaseModel):
    skill: str = Field(min_length=1, max_length=120)
    status: Literal["not_started", "in_progress", "completed"]
    confirm_acquired: bool = False


class WorkflowReference(BaseModel):
    workflow_id: str


class ExplanationResponse(BaseModel):
    answer: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class AccountRegister(BaseModel):
    full_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]{2,}", value):
            raise ValueError("Enter a valid email address.")
        return value

    def model_post_init(self, __context: Any) -> None:
        self.full_name = self.full_name.strip()
        self.email = self.validate_email(self.email)
        if not self.full_name:
            raise ValueError("Enter your full name.")


class AccountLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    def model_post_init(self, __context: Any) -> None:
        self.email = AccountRegister.validate_email(self.email)


class AccountUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=100)

    def model_post_init(self, __context: Any) -> None:
        self.full_name = self.full_name.strip()
        if not self.full_name:
            raise ValueError("Enter your full name.")


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    used_model: bool
    history: list[dict[str, str]]
    execution: dict[str, Any] | None = None
    citations: list[dict[str, str]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    detail: str
