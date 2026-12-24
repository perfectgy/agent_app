import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.types import Command

from app.models.schemas import ChatRequest, ApproveRequest
from app.models.state import AgentState  # noqa: F401 仅用于类型参考
from app.persistence.thread_meta import bind_or_check_thread_owner

router = APIRouter()

# 由 app.main.lifespan 赋值
app_graph = None

INTERNAL_TAGS = {
    "internal_summary",
    "internal_router",
    "internal_planner",
    "internal_worker",
    "internal_coder",
    "internal_reviewer",
}


@router.post("/chat")
async def chat_endpoint(req: ChatRequest):
    config = {
        "configurable": {
            "thread_id": req.thread_id,
            "user_id": req.user_id,
        }
    }
    bind_or_check_thread_owner(req.thread_id, req.user_id)

    state = await app_graph.aget_state(config)
    if not state.values:
        input_state = {
            "messages": [
                SystemMessage(content="你是一个任务助手。"),
                HumanMessage(content=req.message),
            ],
            "user_id": req.user_id,
            "route": "general",
            "route_reason": "",
            "plan": [],
            "current_task_id": None,
            "worker_messages": [],
            "worker_results": [],
            "supervisor_round": 0,
            "city": None,
            "celsius": None,
            "fahrenheit": None,
            "summary": "",
            "summary_upto": 0,
            "code_artifact": "",
            "review_passed": False,
            "review_comments": "",
            "review_round": 0,
        }
    else:
        if state.values.get("user_id") and state.values["user_id"] != req.user_id:
            raise HTTPException(status_code=403, detail="thread_id 不属于当前用户")
        input_state = {
            "messages": [HumanMessage(content=req.message)],
            "user_id": req.user_id,
        }

    print(f"🚀 收到 /chat 流式请求，thread_id={req.thread_id}")

    async def event_generator():
        try:
            async for event in app_graph.astream_events(
                input_state, config=config, version="v2"
            ):
                tags = event.get("tags") or []
                if any(t in tags for t in INTERNAL_TAGS):
                    continue
                if event["event"] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    if chunk.content:
                        yield (
                            f"data: {json.dumps({'type': 'token', 'content': chunk.content}, ensure_ascii=False)}\n\n"
                        )

            final_state = await app_graph.aget_state(config)

            if final_state.next:
                pending_payload = {}
                if final_state.tasks and len(final_state.tasks) > 0:
                    interrupts = final_state.tasks[0].interrupts
                    if interrupts:
                        pending_payload = interrupts[0].value

                print(f"⏸️ 图已挂起，等待审批：{pending_payload}")
                yield (
                    f"data: {json.dumps({'type': 'interrupt', 'payload': pending_payload}, ensure_ascii=False)}\n\n"
                )
            else:
                last_msg = final_state.values["messages"][-1]
                reply = last_msg.content if hasattr(last_msg, "content") else str(last_msg)
                yield (
                    f"data: {json.dumps({'type': 'completed', 'reply': reply}, ensure_ascii=False)}\n\n"
                )
        except Exception as e:
            yield (
                f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
            )

        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/approve")
async def approve_endpoint(req: ApproveRequest):
    config = {
        "configurable": {
            "thread_id": req.thread_id,
            "user_id": req.user_id,
        }
    }
    bind_or_check_thread_owner(req.thread_id, req.user_id)

    state = await app_graph.aget_state(config)
    if not state.next:
        raise HTTPException(status_code=400, detail="当前 thread 没有挂起的任务，无需审批。")
    if state.values.get("user_id") and state.values["user_id"] != req.user_id:
        raise HTTPException(status_code=403, detail="thread_id 不属于当前用户")

    print(f"▶️ 收到 /approve 请求，thread_id={req.thread_id}，approved={req.approved}")

    resume_data = {"approved": req.approved}

    async def event_generator():
        try:
            async for event in app_graph.astream_events(
                Command(resume=resume_data), config=config, version="v2"
            ):
                tags = event.get("tags") or []
                if any(t in tags for t in INTERNAL_TAGS):
                    continue
                if event["event"] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    if chunk.content:
                        yield (
                            f"data: {json.dumps({'type': 'token', 'content': chunk.content}, ensure_ascii=False)}\n\n"
                        )

            final_state = await app_graph.aget_state(config)
            if final_state.next:
                pending_payload = {}
                if final_state.tasks and len(final_state.tasks) > 0:
                    interrupts = final_state.tasks[0].interrupts
                    if interrupts:
                        pending_payload = interrupts[0].value
                yield (
                    f"data: {json.dumps({'type': 'interrupt', 'payload': pending_payload}, ensure_ascii=False)}\n\n"
                )
            else:
                last_msg = final_state.values["messages"][-1]
                reply_text = last_msg.content if hasattr(last_msg, "content") else str(last_msg)
                yield (
                    f"data: {json.dumps({'type': 'completed', 'reply': reply_text}, ensure_ascii=False)}\n\n"
                )
        except Exception as e:
            yield (
                f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
            )

        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")