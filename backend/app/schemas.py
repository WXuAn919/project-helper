from __future__ import annotations

from pydantic import BaseModel, Field, HttpUrl


class AnalyzeRequest(BaseModel):
    repo_url: HttpUrl = Field(..., description="GitHub repository URL")
    force: bool = Field(default=False, description="Ignore cached report and analyze again")


class ChatRequest(BaseModel):
    project_id: int
    question: str = Field(..., min_length=1, max_length=4000)
