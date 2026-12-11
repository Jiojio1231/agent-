from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from enterprise_agent.agent.llm import ScriptedChatModel
from enterprise_agent.agent.prompts import role_prompt

m = ScriptedChatModel()
cases = {
    "refund": m.invoke([SystemMessage(content=role_prompt("order")), HumanMessage(content="ORD-1001 我要退款")]),
    "lookup": m.invoke([SystemMessage(content=role_prompt("order")), HumanMessage(content="帮我查 ORD-1002")]),
    "knowledge": m.invoke([SystemMessage(content=role_prompt("knowledge")), HumanMessage(content="报销标准是多少")]),
    "general": m.invoke([SystemMessage(content=role_prompt("general")), HumanMessage(content="你好")]),
}
lines = []
for name, msg in cases.items():
    lines.append(f"[{name}] content={msg.content!r}")
    for call in msg.tool_calls:
        lines.append(f"  tool={call['name']} args={call['args']}")
Path("data/verify_model.txt").write_text("\n".join(lines), encoding="utf-8")