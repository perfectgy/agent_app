import json
from langchain_core.tools import tool

from app.persistence.artifacts import get_artifact


@tool
def read_artifact(
    artifact_id: str,
    offset: int = 0,
    limit: int = 600,
    query: str = "",
) -> dict:
    """读取此前被外置的大工具结果。

    Args:
        artifact_id: 工具消息里给出的 artifact_id。
        offset: 从哪个字符位置开始读，默认 0。
        limit: 最多读取多少字符，默认 600。
        query: 可选关键词；提供时优先返回包含关键词的片段。
    """
    item = get_artifact(artifact_id)
    if not item:
        return {
            "llm_content": f"artifact {artifact_id} 不存在",
            "state_patch": {},
        }

    text = item["payload"].get("llm_content", "")
    if not isinstance(text, str):
        text = json.dumps(text, ensure_ascii=False)

    limit = max(100, min(limit, 1200))

    if query:
        lines = text.splitlines() or [text]
        hits = []
        for i, line in enumerate(lines):
            if query in line:
                start = max(0, i - 1)
                end = min(len(lines), i + 2)
                hits.append("\n".join(lines[start:end]))
        if hits:
            snippet = "\n---\n".join(hits[:3])
            return {
                "llm_content": f"【局部命中 query={query}】\n{snippet[:limit]}",
                "state_patch": {},
            }

    total = len(text)
    chunk = text[offset:offset + limit]
    more = offset + limit < total
    return {
        "llm_content": (
            f"【artifact 局部读取】id={artifact_id}, offset={offset}, limit={limit}, "
            f"total={total}, more={more}\n{chunk}"
        ),
        "state_patch": {},
    }