from typing import Literal
from pydantic import BaseModel


class ChatRequest(BaseModel):
    thread_id: str
    user_id: str = "u1"
    message: str

class ApproveRequest(BaseModel):
    thread_id: str
    user_id: str = "u1"
    approved: bool

class RouteDecision(BaseModel):
    route: Literal["weather", "memory", "general", "multi", "code"]
    reason: str

class PlanTaskModel(BaseModel):
    worker: Literal["weather", "memory"]
    instruction: str


class PlanModel(BaseModel):
    tasks: list[PlanTaskModel]

class ReviewDecision(BaseModel):
    passed: bool
    issues: list[str]
    summary: str