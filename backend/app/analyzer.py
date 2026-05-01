from __future__ import annotations

import asyncio
from typing import AsyncIterator

from . import db
from .indexer import index_repository
from .llm import generate_llm_report, generate_local_report, llm_enabled, llm_fallback_note
from .repository import clone_or_refresh, normalize_repo_url, repo_hash, repo_local_path
from .sse import sse


async def analyze_stream(repo_url: str, force: bool = False) -> AsyncIterator[str]:
    try:
        normalized = normalize_repo_url(repo_url)
        local_path = repo_local_path(normalized)
        hashed = repo_hash(normalized)

        cached = db.get_project_by_url(normalized)
        if cached and cached.get("status") == "ready" and cached.get("report") and not force:
            yield sse("progress", {"step": "cache", "message": "命中缓存，直接读取已生成报告", "percent": 100})
            yield sse("done", {"project": cached, "cached": True})
            return

        project = db.upsert_project(
            repo_url=normalized,
            repo_hash=hashed,
            local_path=local_path,
            status="running",
            error=None,
        )
        yield sse("project", {"project": project})

        yield sse("progress", {"step": "clone", "message": "正在克隆或复用 GitHub 仓库", "percent": 12})
        try:
            clone_message = await asyncio.to_thread(clone_or_refresh, normalized, local_path, force)
        except Exception as exc:
            if cached and cached.get("report"):
                ready = db.upsert_project(
                    repo_url=normalized,
                    repo_hash=hashed,
                    local_path=local_path,
                    status="ready",
                    error=None,
                )
                yield sse(
                    "progress",
                    {
                        "step": "cache",
                        "message": "仓库同步失败，已回退到上一份缓存报告",
                        "percent": 100,
                    },
                )
                yield sse("done", {"project": ready, "cached": True, "warning": str(exc)})
                return
            raise
        yield sse("progress", {"step": "clone", "message": clone_message, "percent": 28})

        yield sse("progress", {"step": "index", "message": "正在扫描目录、语言、依赖和入口文件", "percent": 46})
        index = await asyncio.to_thread(index_repository, local_path)
        summary = {
            "file_count": index.get("file_count", 0),
            "languages": index.get("languages", []),
            "entrypoints": index.get("entrypoints", []),
            "dependencies": index.get("dependencies", [])[:10],
        }
        db.upsert_project(
            repo_url=normalized,
            repo_hash=hashed,
            local_path=local_path,
            status="running",
            summary=summary,
            index=index,
        )
        yield sse("progress", {"step": "index", "message": f"索引完成：{index.get('file_count', 0)} 个文件", "percent": 62})

        if llm_enabled():
            yield sse("progress", {"step": "llm", "message": "正在调用 DeepSeek V4 生成完整报告", "percent": 74})
            try:
                report = await generate_llm_report(normalized, index)
            except Exception as exc:
                yield sse(
                    "progress",
                    {
                        "step": "fallback",
                        "message": "DeepSeek 调用失败，已切换到本地启发式报告",
                        "percent": 82,
                    },
                )
                report = generate_local_report(normalized, index) + llm_fallback_note(exc)
        else:
            yield sse("progress", {"step": "local", "message": "未配置 DeepSeek Key，生成本地启发式报告", "percent": 74})
            report = generate_local_report(normalized, index)

        ready = db.upsert_project(
            repo_url=normalized,
            repo_hash=hashed,
            local_path=local_path,
            status="ready",
            report=report,
            summary=summary,
            index=index,
            error=None,
        )
        yield sse("progress", {"step": "done", "message": "分析完成，报告已写入缓存", "percent": 100})
        yield sse("done", {"project": ready, "cached": False})
    except Exception as exc:
        payload = {"message": str(exc)}
        if "normalized" in locals() and "hashed" in locals() and "local_path" in locals():
            payload["project"] = db.upsert_project(
                repo_url=normalized,
                repo_hash=hashed,
                local_path=local_path,
                status="failed",
                error=str(exc),
            )
        yield sse("error", payload)
