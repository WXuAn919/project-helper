from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, HttpUrl


class AnalyzeRequest(BaseModel):
    repo_url: HttpUrl = Field(..., description="GitHub repository URL")
    force: bool = Field(default=False, description="Ignore cached report and analyze again")


class ChatRequest(BaseModel):
    project_id: int
    question: str = Field(..., min_length=1, max_length=4000)
    file_path: Optional[str] = Field(default=None, max_length=2000)


class FileContentRequest(BaseModel):
    project_id: int
    path: str = Field(..., min_length=1, max_length=2000)
