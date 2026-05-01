from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from . import db
from .analyzer import analyze_stream
from .config import get_settings
from .files import list_source_files, project_root, read_source_file
from .llm import llm_enabled, llm_fallback_note, local_answer, stream_llm_answer
from .schemas import AnalyzeRequest, ChatRequest, FileContentRequest
from .sse import sse


settings = get_settings()

app = FastAPI(title="Project Helper API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


@app.get("/health")
def health() -> dict[str, object]:
    return {"ok": True, "llm_enabled": llm_enabled()}


@app.get("/api/projects")
def projects() -> list[dict]:
    return db.list_projects()


@app.get("/api/projects/{project_id}")
def project_detail(project_id: int) -> dict:
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


@app.get("/api/projects/{project_id}/files")
def project_files(project_id: int) -> dict:
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    root = project_root(project)
    return {"files": list_source_files(root)}


@app.post("/api/files/content")
def file_content(request: FileContentRequest) -> dict:
    project = db.get_project(request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    try:
        return read_source_file(project_root(project), request.path)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="文件不存在")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/projects/{project_id}/chat/history")
def chat_history(project_id: int) -> dict:
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return {"messages": db.list_chat_messages(project_id)}


@app.post("/api/analyze/stream")
async def analyze(request: AnalyzeRequest) -> StreamingResponse:
    return StreamingResponse(
        analyze_stream(str(request.repo_url), request.force),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/chat/stream")
async def chat(request: ChatRequest) -> StreamingResponse:
    project = db.get_project(request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    if project.get("status") != "ready":
        raise HTTPException(status_code=409, detail="项目尚未分析完成")
    root = Path(project["local_path"])
    index = project.get("index_json") or {}

    async def event_stream():
        answer_parts: list[str] = []
        yield sse("progress", {"message": "正在检索源码上下文"})
        try:
            if llm_enabled():
                yield sse("progress", {"message": "正在调用 LangChain + DeepSeek 流式回答"})
                try:
                    async for token in stream_llm_answer(root, index, request.question, request.file_path):
                        answer_parts.append(token)
                        yield sse("token", {"text": token})
                except Exception as exc:
                    answer = local_answer(root, request.question, index, request.file_path) + llm_fallback_note(exc)
                    for chunk in [answer[i : i + 80] for i in range(0, len(answer), 80)]:
                        answer_parts.append(chunk)
                        yield sse("token", {"text": chunk})
            else:
                answer = local_answer(root, request.question, index, request.file_path)
                for chunk in [answer[i : i + 80] for i in range(0, len(answer), 80)]:
                    answer_parts.append(chunk)
                    yield sse("token", {"text": chunk})
            final_answer = "".join(answer_parts)
            db.add_chat_message(request.project_id, "user", request.question)
            db.add_chat_message(request.project_id, "assistant", final_answer)
            yield sse("done", {"ok": True})
        except Exception as exc:
            yield sse("error", {"message": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
