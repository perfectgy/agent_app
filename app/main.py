from contextlib import asynccontextmanager, AsyncExitStack

from fastapi import FastAPI
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.config import CHECKPOINT_DB
from app.graph.builder import build_workflow
from app.persistence.audit import init_audit_db
from app.persistence.artifacts import init_artifact_db
from app.persistence.thread_meta import init_meta_db
from app.persistence import ltm
from app.api import routes

exit_stack = AsyncExitStack()
checkpointer = None
app_graph = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global checkpointer, app_graph

    init_audit_db()
    init_artifact_db()
    init_meta_db()
    ltm.init_ltm()

    checkpointer = await exit_stack.enter_async_context(
        AsyncSqliteSaver.from_conn_string(CHECKPOINT_DB)
    )
    await checkpointer.setup()

    workflow = build_workflow()
    app_graph = workflow.compile(
        checkpointer=checkpointer,
        store=ltm.ltm_store,
    )
    routes.app_graph = app_graph

    yield

    await exit_stack.aclose()
    ltm.close_ltm()


web_app = FastAPI(lifespan=lifespan)
web_app.include_router(routes.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(web_app, host="0.0.0.0", port=8000)