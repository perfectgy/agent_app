
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.config import EXTERNALIZE_CHARS
from app.models.state import AgentState
from app.persistence.artifacts import save_artifact
from app.persistence.audit import write_audit
from app.tools import tool_map, sensitive_tools


def tools_node(state: AgentState, config: RunnableConfig):
    is_worker_context = (
        state.get("route") == "multi"
        and state.get("current_task_id") is not None
    )

    if is_worker_context:
        worker_messages = state.get("worker_messages") or []
        if not worker_messages:
            return {"worker_messages": []}
        last_msg = worker_messages[-1]
    else:
        last_msg = state["messages"][-1]

    tool_messages = []
    state_updates = {}

    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or "unknown"
    )



    tool_calls = getattr(last_msg, "tool_calls", [])
    if not tool_calls:
        if is_worker_context:
            return {"worker_messages": []}
        return {"messages": []}

    for tool_call in tool_calls:
        name = tool_call["name"]
        args = tool_call["args"]
        tool_call_id = tool_call["id"]

        print(f"  🔧 [Node: tools] 执行工具：{name}，参数：{args}")

        write_audit(
            thread_id,
            "model_intent",
            {"tool": name, "args": args, "tool_call_id": tool_call_id},
            user_id=user_id,
        )

        if name in sensitive_tools:
            print(f"  🛑 [HITL] 拦截到敏感工具：{name}，等待人工审批...")
            decision = interrupt({
                "action": name,
                "args": args,
                "question": f"是否批准执行 {name}？",
            })

            approved = bool(decision.get("approved"))

            write_audit(
                thread_id,
                "human_approval",
                {"tool": name, "args": args, "approved": approved},
                user_id=user_id,
            )

            if not approved:
                print(f"  ❌ [HITL] 人类拒绝了 {name}")
                tool_messages.append(ToolMessage(
                    content="【系统提示】用户拒绝了该工具的执行。请不要重试此工具，尝试直接回答或换一种方式。",
                    tool_call_id=tool_call_id,
                ))
                continue

            print(f"  ✅ [HITL] 人类批准了 {name}")

        try:
            tool_obj = tool_map[name]
            call_args = dict(args)

            if name in ("remember_memory", "recall_memory"):
                if not user_id or user_id == "unknown":
                    raise ValueError("缺少 user_id，无法访问长期记忆")
                call_args["user_id"] = user_id

            tool_result = tool_obj.func(**call_args)

            if name == "remember_memory":
                write_audit(
                    thread_id,
                    "memory_write",
                    {"key": args.get("key"), "value": args.get("value")},
                    user_id=user_id,
                )
            elif name == "recall_memory":
                write_audit(
                    thread_id,
                    "memory_recall",
                    {"query": args.get("query", "")},
                    user_id=user_id,
                )

        except Exception as e:
            write_audit(
                thread_id,
                "tool_execution_error",
                {"tool": name, "args": args, "error": str(e)},
                user_id=user_id,
            )
            tool_messages.append(ToolMessage(
                content=f"工具执行失败：{str(e)}",
                tool_call_id=tool_call_id,
            ))
            continue

        llm_content = tool_result["llm_content"]
        patch = tool_result.get("state_patch", {})

        artifact_id = None
        externalized = False

        if name != "read_artifact" and len(llm_content) > EXTERNALIZE_CHARS:
            artifact_id = save_artifact(
                thread_id,
                name,
                {
                    "llm_content": llm_content,
                    "state_patch": patch,
                    "raw_args": args,
                },
                summary=llm_content[:120],
            )
            externalized = True
            preview = llm_content[:120]
            content_for_model = (
                f"【工具结果已外置】tool={name}, artifact_id={artifact_id}。"
                f"摘要：{preview}... "
                f"如需完整内容，请调用 read_artifact(artifact_id='{artifact_id}')。"
            )
            print(f"  📦 [Node: tools] 大结果已外置：{name} -> {artifact_id}")
        else:
            content_for_model = llm_content

        tool_messages.append(ToolMessage(
            content=content_for_model,
            tool_call_id=tool_call_id,
        ))

        if patch:
            print(f"  📥 [Node: tools] 拦截到业务状态更新：{patch}")
            state_updates.update(patch)
            write_audit(
                thread_id,
                "business_fact_committed",
                {"tool": name, "state_patch": patch},
                user_id=user_id,
            )

        write_audit(
            thread_id,
            "tool_result",
            {
                "tool": name,
                "args": args,
                "llm_content": llm_content if not externalized else content_for_model,
                "raw_state_patch": patch,
                "artifact_id": artifact_id,
                "externalized": externalized,
            },
            user_id=user_id,
        )

        if name == "read_artifact":
            write_audit(
                thread_id,
                "artifact_read",
                {"tool": name, "args": args, "artifact_id": args.get("artifact_id")},
                user_id=user_id,
            )

    result = {**state_updates}
    if is_worker_context:
        existing = list(state.get("worker_messages") or [])
        result["worker_messages"] = [*existing, *tool_messages]
    else:
        result["messages"] = tool_messages
    return result