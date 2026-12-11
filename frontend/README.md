# Nova AI Frontend

Nova AI 是与 Agent 网关分开开发和部署的静态前端项目。`index.html`、`app.js`、`agent-client.js`、`styles.css` 和 `assets/` 只负责浏览器体验。此项目不引入后端源码、网关代理、API 服务密钥或 Agent 启动脚本。

## 本地启动

需要 Node.js 18 或更高版本，不需要安装 npm 依赖：

```powershell
npm run dev
```

默认预览地址为 `http://localhost:5174`；也可用 `PORT` 指定端口。随后单独启动已有 Agent 网关，默认地址为 `http://localhost:8000`。

## 连接独立 Agent 网关

首次打开前端时，在左上方工作台连接状态或「设置 → Enterprise Agent 网关」中配置网关地址、由网关签发的 API Key、租户 ID 和用户 ID。API Key 仅保存于当前标签页的 `sessionStorage`；页面不会把 API Key 写入前端配置、URL、日志或持久化浏览器存储。仅 localhost 开发预填演示密钥 `demo-key`。

网关须使用 `AGENT_CORS_ORIGINS` 显式允许前端的完整 origin。例如本地预览可在网关环境中配置：

```dotenv
AGENT_CORS_ORIGINS=http://localhost:5174,http://127.0.0.1:5174
```

实际部署时，将示例替换成前端的 HTTPS origin；不要使用 `*`。通过 HTTPS 提供的网页应连接 HTTPS 网关。无需同时开放 Cookie 凭据，前端使用网关现有的 `X-API-Key`、`X-Tenant-Id`、`X-User-Id` 鉴权方式。

网关只接受无认证信息的健康检查；对话、流式对话、审批、会话历史和用户信息均请求已有 FastAPI `/api/v1` 接口，并继续由后端执行 Agent 路由、工具权限、制度检索、审批、审计及速率限制。

连接成功后，前端会自动请求 `/api/v1/models`，并在顶栏和设置页填充模型下拉列表。切换模型会保存到当前浏览器，并随后续对话和创作工具请求发送到 Agent 网关。设置页点击“保存并连接 Agent”会刷新服务端模型目录。

## 功能

- 响应式设计、五个导航页面、文档编辑和导入导出。
- 对话直接发送至 FastAPI Agent。展示网关回复、制度引用及真实的退款等人工审批流程。
- 写作和代码生成通过独立 Agent 网关调用；CSV 分析及思维导图由前端本地处理。
- 模型目录自动发现，支持运行中切换对话模型。
- 使用 Web Audio API 生成本地专注音景，不加载第三方媒体。

`npm run check` 验证三个 JavaScript 文件的语法。
