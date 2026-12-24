from langchain_core.tools import tool


@tool
def get_weather(city: str) -> dict:
    """获取指定城市的实时天气信息

    Args:
        city: 城市名称，必须是中文，例如“北京”、“上海”。
    """
    print(f"【工具执行】调用 get_weather，city={city}")

    temp_val = 22
    return {
        "llm_content": f"{city} 天气：{temp_val}°C，晴天，湿度65%",
        "state_patch": {
            "city": city,
            "celsius": temp_val,
        },
    }