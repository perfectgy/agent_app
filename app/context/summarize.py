import json

from langchain_core.messages import SystemMessage, HumanMessage

from app.models.llm import summary_llm


def summarize_old_messages(old_summary: str, pending_messages: list) -> str:
    transcript = []
    for m in pending_messages:
        role = getattr(m, "type", type(m).__name__)
        content = getattr(m, "content", "")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, default=str)
        tool_calls = getattr(m, "tool_calls", None)
        if tool_calls:
            content = (
                f"{content}\n[工具调用] "
                f"{json.dumps(tool_calls, ensure_ascii=False, default=str)}"
            )
        transcript.append(f"{role}: {content[:800]}")

    prompt = f"""已有摘要：
      {old_summary or "无"}

      新增历史：
      {chr(10).join(transcript)}

      请合并成极简结构化摘要，最多 200 个汉字，只用短句列表，不要表格，不要寒暄。必须保留：
      1. 用户目标与约束
      2. 已确认业务事实（城市、温度、计算结果、artifact_id）
      3. 未决问题与下一步
      不要编造。
    """

    resp = summary_llm.invoke(
        [
            SystemMessage(content="你是对话压缩器，只输出结构化事实摘要。"),
            HumanMessage(content=prompt),
        ],
        config={"tags": ["internal_summary"]},
    )
    return resp.content or old_summary