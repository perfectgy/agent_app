from typing import TypedDict, Annotated, Optional
from operator import add


class AgentState(TypedDict):
    messages: Annotated[list, add]
    user_id: str
    route: str
    route_reason: str
    plan: list
    current_task_id: Optional[str]
    worker_messages: list          
    worker_results: list
    supervisor_round: int
    code_artifact: str
    review_passed: bool
    review_comments: str
    review_round: int
    city:str
    celsius: Optional[float]
    fahrenheit: float
    summary: str
    summary_upto: int