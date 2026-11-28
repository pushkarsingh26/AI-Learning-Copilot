from typing import Annotated
from pydantic import BaseModel, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
InputText = Annotated[Text, Field(max_length=4000)]


class HealthResponse(BaseModel):
    status: str


class UploadResponse(BaseModel):
    message: str
    chunks: int


class AskRequest(BaseModel):
    question: InputText


class AskResponse(BaseModel):
    answer: str
    sources: list[str]


class QuizRequest(BaseModel):
    topic: InputText


class QuizOption(BaseModel):
    question: Text
    options: Annotated[list[Text], Field(min_length=4, max_length=4)]
    answer: Text

    @model_validator(mode="after")
    def valid_choices(self):
        if (
            len({s.casefold() for s in self.options}) != 4
            or self.answer not in self.options
        ):
            raise ValueError(
                "Four distinct choices and a matching answer are required."
            )
        return self


class FlashcardResponse(BaseModel):
    front: Text
    back: Text


class SubmitQuizRequest(QuizRequest):
    score: int = Field(ge=0, strict=True)
    total: int = Field(gt=0, strict=True)

    @model_validator(mode="after")
    def valid_score(self):
        if self.score > self.total:
            raise ValueError("Score exceeds total.")
        return self


class ProgressAttempt(BaseModel):
    topic: str
    score: int
    total: int
    created_at: str


class ProgressResponse(BaseModel):
    overall_accuracy: float
    attempts: list[ProgressAttempt]


class WeakTopic(BaseModel):
    topic: str
    accuracy: float


class Message(BaseModel):
    message: str


class AdaptiveQuizResponse(BaseModel):
    topic: str
    quiz: list[QuizOption]
