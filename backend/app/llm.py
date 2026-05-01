from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

from .config import get_settings
from .files import ensure_inside_root
from .indexer import safe_read, search_code


REPORT_SYSTEM_PROMPT = """你是 project-helper，一个全栈源码讲解专家。
请用中文输出给新手也能看懂的完整分析报告。要求：
1. 不要空泛，要结合目录、依赖、入口文件、核心模块推断。
2. 每个概念先说人话，再说技术细节。
3. 必须覆盖：项目概述、技术栈、目录结构、启动/入口、核心模块、数据流、设计模式、阅读路线、二次开发建议、风险和待确认点。
4. Markdown 格式，代码路径用反引号。
"""


def llm_enabled() -> bool:
    return bool(get_settings().deepseek_api_key)


def create_chat_model(streaming: bool = False) -> Any:
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    if not settings.deepseek_api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置")
    return ChatOpenAI(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        model=settings.deepseek_model,
        temperature=0.2,
        streaming=streaming,
        reasoning_effort="high",
        extra_body={"thinking": {"type": "enabled"}},
    )


def compact_context(index: dict[str, Any]) -> str:
    languages = "\n".join(f"- {name}: {count} 个文件" for name, count in index.get("languages", []))
    deps = []
    for item in index.get("dependencies", [])[:12]:
        packages = ", ".join(item.get("packages", [])[:20])
        deps.append(f"- `{item['file']}`: {item['kind']}" + (f"；依赖：{packages}" if packages else ""))
    top_files = "\n".join(f"- `{item['path']}` ({item['language']}, {item['size']} bytes)" for item in index.get("top_files", [])[:25])
    entrypoints = "\n".join(f"- `{path}`" for path in index.get("entrypoints", [])[:20]) or "- 暂未自动识别"
    tree = "\n".join(index.get("tree", [])[:240])
    return f"""文件数量：{index.get('file_count')}
总大小：{index.get('total_bytes')} bytes

主要语言：
{languages or "- 暂无"}

依赖/配置文件：
{chr(10).join(deps) or "- 暂无"}

入口候选：
{entrypoints}

较大的核心文件候选：
{top_files or "- 暂无"}

目录树：
```text
{tree}
```
"""


async def generate_llm_report(repo_url: str, index: dict[str, Any]) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage

    model = create_chat_model(streaming=False)
    prompt = f"仓库地址：{repo_url}\n\n源码索引：\n{compact_context(index)}"
    result = await model.ainvoke([SystemMessage(content=REPORT_SYSTEM_PROMPT), HumanMessage(content=prompt)])
    return str(result.content)


def generate_local_report(repo_url: str, index: dict[str, Any]) -> str:
    languages = index.get("languages", [])
    primary = languages[0][0] if languages else "暂未识别"
    deps = index.get("dependencies", [])
    entries = index.get("entrypoints", [])
    tree = "\n".join(index.get("tree", [])[:160])
    tech_lines = "\n".join(f"- {name}: {count} 个文件" for name, count in languages[:12]) or "- 暂未识别到主要语言"
    dep_lines = "\n".join(
        f"- `{item['file']}`：{item['kind']}"
        + (f"，关键依赖：{', '.join(item.get('packages', [])[:12])}" if item.get("packages") else "")
        for item in deps[:12]
    ) or "- 暂未发现常见依赖清单"
    entry_lines = "\n".join(f"- `{entry}`" for entry in entries[:15]) or "- 暂未自动识别入口文件，请优先查看 README 和配置文件"
    top_lines = "\n".join(
        f"- `{item['path']}`：{item['language']}，约 {item.get('lines') or '?'} 行"
        for item in index.get("top_files", [])[:12]
    ) or "- 暂无"

    return f"""# 项目分析报告

> 当前未配置 DeepSeek API Key，本报告由本地源码索引启发式生成。配置 `DEEPSEEK_API_KEY` 后可获得更深入的 AI 分析。

## 1. 项目概述

这个仓库是 `{repo_url}`。从文件类型看，它主要是一个 **{primary}** 项目。系统已经扫描到 {index.get("file_count", 0)} 个可读源码/配置文件。你可以把它理解成：先看入口文件和配置文件，弄清楚“程序从哪里启动”，再沿着核心目录往下读。

## 2. 技术栈

{tech_lines}

依赖和工程配置线索：

{dep_lines}

## 3. 目录结构

```text
{tree}
```

## 4. 启动入口

下面这些文件名通常承担“程序入口”或“主界面入口”的角色：

{entry_lines}

## 5. 核心模块候选

文件越大不一定越重要，但通常包含较多业务逻辑或配置。建议优先打开这些文件确认职责：

{top_lines}

## 6. 数据流怎么读

用最朴素的话说，读项目就是找三件事：

1. 输入从哪里进来：HTTP 路由、CLI 命令、页面事件、定时任务或主函数。
2. 中间怎么处理：service、controller、store、utils、model 等目录通常负责加工数据。
3. 输出到哪里去：页面渲染、数据库、文件、外部 API 或命令行输出。

## 7. 可能的设计模式

- 如果存在 `services`、`controllers`、`routes`，大概率是分层架构。
- 如果存在 `components`、`views`、`store`，大概率是前端组件化架构。
- 如果存在 `models`、`schemas`、`repositories`，大概率把数据结构和数据访问拆开了。
- 如果存在大量 `utils` 或 `helpers`，说明项目把通用逻辑抽到工具函数里。

## 8. 新手阅读路线

1. 先读 `README`，确认项目目标和启动方式。
2. 再读依赖文件，知道它用了哪些框架。
3. 打开入口文件，顺着 import/调用链往下看。
4. 找到核心业务目录，每次只追一条功能链路。
5. 遇到看不懂的函数，在右侧问答里直接问“这个函数在项目里起什么作用”。

## 9. 二次开发建议

- 新功能尽量放到已有同类目录里，不要另起一套结构。
- 修改前先搜索已有命名和调用方，避免只改一半。
- 如果项目有测试，先跑测试；没有测试，至少给核心函数补最小用例。

## 10. 风险和待确认点

- 本地启发式报告不会真正理解业务语义，只能根据结构推断。
- 大文件、二进制文件、被忽略目录不会纳入完整索引。
- 如果仓库依赖生成代码或私有子模块，可能需要手动补充上下文。
"""


def referenced_file_context(root: Path, index: dict[str, Any], question: str, file_path: str | None = None) -> str:
    candidates: list[str] = []
    if file_path:
        candidates.append(file_path)
    question_lower = question.lower()
    for item in index.get("files", []):
        path = item.get("path", "")
        name = Path(path).name
        if path and (path.lower() in question_lower or name.lower() in question_lower):
            candidates.append(path)
    seen: set[str] = set()
    blocks: list[str] = []
    for candidate in candidates[:4]:
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            target = ensure_inside_root(root.resolve(), candidate)
            if not target.exists() or not target.is_file():
                continue
            content = safe_read(target, 80_000)
            if not content:
                continue
            rel = target.relative_to(root.resolve()).as_posix()
            blocks.append(f"完整文件：`{rel}`\n```text\n{content[:80_000]}\n```")
        except Exception:
            continue
    return "\n\n".join(blocks)


async def stream_llm_answer(
    root: Path,
    index: dict[str, Any],
    question: str,
    file_path: str | None = None,
) -> AsyncIterator[str]:
    from langchain_core.messages import HumanMessage, SystemMessage

    hits = search_code(root, question, limit=10)
    snippets = []
    for hit in hits:
        snippet_text = "\n\n".join(item["code"] for item in hit.get("snippets", []))
        snippets.append(f"文件：`{hit['path']}`\n```text\n{snippet_text}\n```")
    direct_files = referenced_file_context(root, index, question, file_path)
    context = "\n\n".join(part for part in [direct_files, "\n\n".join(snippets)] if part) or compact_context(index)
    system = """你是 project-helper 的源码问答 Agent。
你已经自动搜索了相关源码片段。回答时要引用文件路径，先给结论，再解释依据。
如果证据不足，请明确说明还应该看哪些文件。"""
    prompt = f"用户问题：{question}\n\n相关源码上下文：\n{context}"
    model = create_chat_model(streaming=True)
    async for chunk in model.astream([SystemMessage(content=system), HumanMessage(content=prompt)]):
        content = getattr(chunk, "content", "")
        if content:
            yield str(content)


def local_answer(root: Path, question: str, index: dict[str, Any] | None = None, file_path: str | None = None) -> str:
    direct_files = referenced_file_context(root, index or {}, question, file_path)
    hits = search_code(root, question, limit=8)
    if direct_files:
        return "我先打开相关源码文件，下面是可直接核对的内容：\n\n" + direct_files
    if not hits:
        return "我在源码里没有直接搜到明显匹配。建议换一个更具体的关键词，比如函数名、类名、页面名或报错文本。"
    sections = ["我先根据本地代码搜索给你一个可验证的答案：\n"]
    for hit in hits[:5]:
        sections.append(f"## `{hit['path']}`")
        for snippet in hit.get("snippets", [])[:2]:
            sections.append(f"命中第 {snippet['line']} 行附近：\n```text\n{snippet['code']}\n```")
    sections.append(
        "\n这些片段是最相关的入口。当前未配置 `DEEPSEEK_API_KEY`，所以我没有调用大模型综合推理；配置后会使用 LangChain + DeepSeek 做流式回答。"
    )
    return "\n\n".join(sections)


def llm_fallback_note(error: Exception) -> str:
    return (
        "\n\n> DeepSeek 调用失败，已自动切换到本地源码索引模式。"
        f"错误信息：`{str(error)}`"
    )


def read_relative_file(root: Path, relative_path: str, limit: int = 24_000) -> str:
    target = (root / relative_path).resolve()
    if not str(target).startswith(str(root.resolve())):
        raise ValueError("文件路径越界")
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(relative_path)
    return safe_read(target, limit)
