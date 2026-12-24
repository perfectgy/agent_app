"""Tool registry and route-based tool groups."""

from app.tools.weather import get_weather
from app.tools.calculator import calcular
from app.tools.artifact import read_artifact
from app.tools.memory import remember_memory, recall_memory

all_tools = [
    get_weather,
    calcular,
    read_artifact,
    remember_memory,
    recall_memory,
]

tool_map = {t.name: t for t in all_tools}

sensitive_tools = ["get_weather"]

# E1 Router 工具分组：
# 记忆和 artifact 作为通用能力，避免“查天气并要求记住偏好”时丢工具
common_tools = [read_artifact, remember_memory, recall_memory]

skill_tools = {
    "weather": [get_weather, calcular],
    "memory": [],
    "general": [],
}

worker_tools_map = {
    "weather": [get_weather, calcular, read_artifact],
    "memory": [remember_memory, recall_memory, read_artifact],
}

def tools_for_route(route: str):
    return common_tools + skill_tools.get(route, [])
