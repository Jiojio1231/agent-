# Enterprise Agent Demo

FastAPI + LangGraph 企业级 Agent 示例。默认离线可跑，适合边读代码边理解生产级 Agent 的工程结构。

## 已实现的能力

- LangGraph 编排：`guard -> supervisor -> agent <-> tools -> approval -> act -> finalize`
- 意图路由：制度检索、订单查询、通用问答三条分支
- ReAct 工具循环：模型输出工具调用，工具结果回灌上下文，步数上限防死循环
- 人工审批：退款等副作用操作通过 `interrupt()` 暂停，使用 `Command(resume=...)` 从断点恢复
- 持久化：SQLite checkpoint，服务重启后待审批会话仍能恢复
- 企业工程化：API Key 鉴权、多租户、RBAC、工具超时、审计日志、统一错误响应、请求 ID、SSE 流式
- 输入护栏：长度限制、提示词注入拦截、敏感信息脱敏
- 测试：图逻辑 6 个、接口 8 个

## 快速开始

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,openai]"
Copy-Item .env.example .env
uvicorn enterprise_agent.main:app --reload --port 8000
```

打开 http://127.0.0.1:8000/docs 查看 OpenAPI 文档。

## 目录结构

```text
src/enterprise_agent/
  main.py                 FastAPI 应用与 lifespan
  api/
    deps.py               依赖注入、当前身份
    schemas.py            请求/响应模型
    exception_handlers.py 统一错误格式
    routes/               health / chat / admin
  core/
    config.py             配置（环境变量覆盖）
    security.py           API Key、租户、RBAC、限流
    middleware.py         请求 ID、访问日志
    errors.py             业务异常
    container.py          应用容器
  agent/
    state.py              LangGraph 状态与 reducer
    graph.py              图构建与条件路由
    llm.py                离线脚本模型 / OpenAI 模型
    prompts.py            提示词
    checkpointer.py       SQLite / 内存 checkpoint
    nodes/                各节点实现
  tools/
    registry.py           工具注册、权限、超时、审计
    knowledge.py          制度检索
    orders.py             订单、退款、工单
  services/agent_service.py  运行、流式、审批恢复、会话查询
tests/                    单元与接口测试
```

## 接口示例

所有 `/api/v1` 接口都需要 `X-API-Key` 请求头。

```powershell
$h = @{ "X-API-Key" = "demo-key"; "X-Tenant-Id" = "demo-tenant" }

# 普通对话
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat `
  -Headers $h -ContentType "application/json; charset=utf-8" `
  -Body '{"message":"你好"}'

# 制度检索
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat `
  -Headers $h -ContentType "application/json; charset=utf-8" `
  -Body '{"message":"出差报销标准是多少？"}'

# 订单查询
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat `
  -Headers $h -ContentType "application/json; charset=utf-8" `
  -Body '{"message":"帮我查 ORD-1003"}'

# 退款：返回 interrupt，等待审批
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat `
  -Headers $h -ContentType "application/json; charset=utf-8" `
  -Body '{"message":"ORD-1001 我要退款","thread_id":"demo-refund"}'

# 审批通过
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/threads/demo-refund/approval `
  -Headers $h -ContentType "application/json; charset=utf-8" `
  -Body '{"decision":"approve","comment":"财务确认"}'

# 查看会话状态
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/threads/demo-refund -Headers $h
```

SSE 流式接口为 `POST /api/v1/chat/stream`，事件依次为 `start`、若干 `node`，最后是 `final` 或 `interrupt`，再以 `done` 结束。

## 代码讲解路线

1. 先读 `agent/state.py`：理解 `messages` 与 `audit` 为什么需要 reducer。
2. 读 `agent/graph.py`：看节点和条件边如何构成 Agent 循环。
3. 读 `agent/nodes/tools.py`：理解副作用工具为什么先进入 `pending_action` 而不是直接执行。
4. 读 `agent/nodes/approval.py`：理解 `interrupt()` 暂停、`Command(resume=...)` 恢复。
5. 读 `services/agent_service.py`：理解 HTTP 层如何包装图和流式输出。
6. 读 `tools/registry.py`：理解企业工具治理：RBAC、超时、统一返回结构。

## 切换到真实模型

```dotenv
AGENT_LLM_PROVIDER=openai
AGENT_LLM_MODEL=gpt-4.1-mini
AGENT_LLM_API_KEY=sk-...
# 可选：兼容 OpenAI 接口的自建服务
AGENT_LLM_BASE_URL=
```

图与工具代码不需要修改，`llm.py` 会返回 `ChatOpenAI`。

网关会自动请求 `{AGENT_LLM_BASE_URL}/models` 读取服务端可用模型。`GET /api/v1/models` 返回模型目录，真实对话请求可在 `model` 字段中指定列表内的模型。Nova 前端连接成功后会自动填充顶栏模型下拉，切换后的模型会用于后续对话和创作工具调用。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 生产化建议

- 把内存订单替换为真实业务服务，并为写操作增加幂等键存储。
- 将 SQLite checkpoint 替换为 Postgres checkpointer，以支持多副本部署。
- API Key 换成企业 SSO / OIDC，角色从令牌声明获取。
- 接入 OpenTelemetry 与 Langfuse，补 token 成本、工具耗时、失败率看板。
- 为工具建立独立版本与变更审批流程；高风险操作由审批服务而非 Agent 服务落地。
- 增加离线评测集、回归测试和灰度发布策略。

## 独立前端项目

Nova AI 工作台位于 [`frontend/`](frontend/README.md)，使用独立启动命令和静态资源目录，不加载或代理 Agent 服务。前端在浏览器中直接请求本项目的 FastAPI `/api/v1` 网关。

本地前端默认运行在 `http://localhost:5174`，请在 Agent 服务 `.env` 中将该地址加入 `AGENT_CORS_ORIGINS`；正式部署时只允许实际前端 origin，并对 HTTPS 环境提供 HTTPS Agent 地址。前端启动与连接设置见 [`frontend/README.md`](frontend/README.md)。
