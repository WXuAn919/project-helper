# Project Helper

项目学习助手：输入 GitHub 仓库地址，自动克隆、索引并生成一份通俗易懂的源码分析报告。支持缓存已分析项目，并对源码进行流式问答。

## 功能

- GitHub 仓库克隆与本地缓存
- SQLite 保存项目、报告、源码索引
- FastAPI 流式进度与流式问答
- LangChain + DeepSeek V4，可通过 OpenAI-compatible API 接入
- 无 API Key 时提供本地启发式分析与检索问答，方便开发测试
- Vue 前端，Markdown 渲染、代码高亮、暗色科技风界面

## 快速启动

### 后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

配置文件在 `backend/.env`。如需启用 DeepSeek，把 `DEEPSEEK_API_KEY` 填进去即可；不填也能使用本地启发式分析。

默认模型为 `deepseek-v4-pro`，可通过 `.env` 中的 `DEEPSEEK_MODEL` 修改。

### 前端

```powershell
cd frontend
npm install
npm run dev
```

前端配置文件在 `frontend/.env`。默认通过 Vite 代理访问后端；如果要直连后端，把 `VITE_API_BASE_URL` 设置为 `http://127.0.0.1:8000`。

打开 Vite 输出的地址即可使用。

## API

- `POST /api/analyze/stream`：提交仓库地址并流式返回分析进度与报告
- `POST /api/chat/stream`：针对项目源码进行流式问答
- `GET /api/projects`：缓存项目列表
- `GET /api/projects/{project_id}`：读取单个项目详情
- `GET /health`：健康检查
