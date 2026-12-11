"""Final answer assembly."""

from __future__ import annotations

from langchain_core.messages import AIMessage

from enterprise_agent.agent.state import AgentState

FALLBACK = "我暂时无法完成该请求，请补充订单号或换个说法再试。"


async def finalize(state: AgentState) -> dict:
    if state.get("final_answer"):
        answer = str(state["final_answer"])
    else:
        answer = ""
        for message in reversed(state.get("messages") or []):
            if isinstance(message, AIMessage) and message.content:
                answer = str(message.content)
                break
        if not answer:
            answer = FALLBACK

    if state.get("error") == "step_limit":
        answer = "处理步骤超过上限，已停止本次运行。请把问题拆小一些再试。"

    return {"final_answer": answer}