"""Model factory with an offline scripted implementation.

`ScriptedChatModel` implements LangChain's BaseChatModel so the exact same
LangGraph loop, tool binding and streaming code paths run without an API key.
Switch `AGENT_LLM_PROVIDER=openai` to use a real model.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatResult

from enterprise_agent.core.config import Settings

ORDER_ID_RE = re.compile(r"(ORD[-\s]?[0-9]{3,})", re.IGNORECASE)


def _extract_order_id(text: str) -> str | None:
    match = ORDER_ID_RE.search(text)
    if not match:
        return None
    return re.sub(r"\s+", "-", match.group(1)).upper()


def _tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:12]}", "type": "tool_call"}


class ScriptedChatModel(BaseChatModel):
    """Deterministic stand-in for a chat model.

    It reads the role marker written by the supervisor and emits tool calls or
    a final answer. Behaviour is intentionally simple and inspectable.
    """

    model_name: str = "scripted"
    temperature: float = 0.0
    bound_tools: tuple[str, ...] = ()

    @property
    def _llm_type(self) -> str:
        return "scripted-chat"

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ):
        names: list[str] = []
        for tool in tools:
            if isinstance(tool, dict):
                fn = tool.get("function") or tool
                name = fn.get("name")
            else:
                name = getattr(tool, "name", None)
            if name:
                names.append(str(name))
        return self.model_copy(update={"bound_tools": tuple(names)})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        message = self._respond(messages)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _respond(self, messages: list[BaseMessage]) -> AIMessage:
        role = "general"
        for item in messages:
            if isinstance(item, SystemMessage):
                match = re.search(r"【角色】\s*(\w+)", str(item.content))
                if match:
                    role = match.group(1)
                    break

        last = messages[-1] if messages else None
        if isinstance(last, ToolMessage):
            return AIMessage(content=self._summarise(last))

        human_text = ""
        for item in reversed(messages):
            if isinstance(item, HumanMessage):
                human_text = str(item.content)
                break

        used_tools = {m.name for m in messages if isinstance(m, ToolMessage)}

        if role == "knowledge":
            if "search_handbook" not in used_tools:
                query = human_text.strip()[:200]
                return AIMessage(content="", tool_calls=[_tool_call("search_handbook", {"query": query})])
            return AIMessage(content="制度检索已完成，请参考上面的结论。")

        if role == "order":
            order_id = _extract_order_id(human_text)
            wants_refund = any(word in human_text for word in ("退款", "退货", "退钱"))
            wants_ticket = any(word in human_text for word in ("工单", "投诉", "反馈"))

            if wants_refund and order_id and "refund_order" not in used_tools:
                return AIMessage(
                    content="",
                    tool_calls=[
                        _tool_call(
                            "refund_order",
                            {"order_id": order_id, "reason": human_text.strip()[:200]},
                        )
                    ],
                )
            if wants_ticket and "create_ticket" not in used_tools:
                return AIMessage(
                    content="",
                    tool_calls=[
                        _tool_call(
                            "create_ticket",
                            {"subject": human_text.strip()[:80], "detail": human_text.strip()[:500]},
                        )
                    ],
                )
            if order_id and "get_order" not in used_tools:
                return AIMessage(
                    content="", tool_calls=[_tool_call("get_order", {"order_id": order_id})]
                )
            if order_id and "get_order" in used_tools:
                return AIMessage(content=self._last_tool_summary(messages))
            if wants_refund and not order_id:
                return AIMessage(content="请提供订单号（例如 ORD-1001），我帮您核对是否符合退款条件。")
            return AIMessage(content="请提供订单号（例如 ORD-1001），我来帮您查询。")

        greetings = ("你好", "您好", "hi", "hello", "嗨")
        if any(word in human_text.lower() for word in greetings):
            return AIMessage(content="您好，我是企业智能助手。可以帮您查询订单、检索制度或提交工单。")
        return AIMessage(
            content=(
                "我可以帮您：\n"
                "1. 检索企业制度（如报销、年假、采购流程）\n"
                "2. 查询订单状态（例如 ORD-1001）\n"
                "3. 申请退款或创建工单\n"
                "请告诉我具体需求。"
            )
        )

    def _last_tool_summary(self, messages: list[BaseMessage]) -> str:
        for item in reversed(messages):
            if isinstance(item, ToolMessage):
                return self._summarise(item)
        return "暂时没有可汇总的结果。"

    def _summarise(self, message: ToolMessage) -> str:
        name = message.name or ""
        try:
            payload = json.loads(str(message.content))
        except (ValueError, TypeError):
            return str(message.content)

        if not payload.get("ok", False):
            error = payload.get("error") or {}
            return f"操作未完成：{error.get('message', '工具执行失败')}"

        data = payload.get("data") or {}

        if name == "search_handbook":
            hits = data.get("hits") or []
            if not hits:
                return "未检索到相关制度条款，建议提交工单由人工确认。"
            lines = [f"找到 {len(hits)} 条相关制度："]
            for index, hit in enumerate(hits[:3], start=1):
                lines.append(f"{index}. 《{hit['title']}》（{hit['source']}）：{hit['snippet']}")
            lines.append("以上内容来自企业制度库，请以原文为准。")
            return "\n".join(lines)

        if name == "get_order":
            return (
                f"订单 {data.get('order_id')} 当前状态：{data.get('status')}，"
                f"金额 ¥{data.get('amount', 0):.2f}，商品：{data.get('item')}。"
                f"{data.get('note', '')}"
            ).strip()

        if name == "refund_order":
            return (
                f"退款已受理：订单 {data.get('order_id')}，金额 ¥{data.get('amount', 0):.2f}，"
                f"退款单号 {data.get('refund_id')}。预计 3 个工作日内到账。"
            )

        if name == "create_ticket":
            return f"工单已创建：{data.get('ticket_id')}，我们会尽快跟进。"

        return json.dumps(data, ensure_ascii=False)


class ChatModelFactory:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def create(self, model_name: str | None = None) -> BaseChatModel:
        if self.settings.llm_provider == "scripted":
            return ScriptedChatModel()
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model_name or self.settings.llm_model,
            api_key=self.settings.llm_api_key,
            base_url=self.settings.llm_base_url,
            temperature=self.settings.llm_temperature,
        )
