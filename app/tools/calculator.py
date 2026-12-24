from typing import Optional
from langchain_core.tools import tool


@tool
def calcular(a: float, b: float, op: str, save_as: Optional[str] = None) -> dict:
    """计算器，支持 + - * /。

    Args:
        a: 运算数1
        b: 运算数2
        op: 运算符，只能是 + - * / 之一。
        save_as: 如果这是最终业务结果，填入目标状态字段名（如 fahrenheit）；如果是中间计算，请省略此参数。
    """
    if op == "+":
        res = a + b
    elif op == "-":
        res = a - b
    elif op == "*":
        res = a * b
    elif op == "/":
        res = a / b if b != 0 else "除零错误"
    else:
        res = "不支持的运算符"

    state_patch = {}
    if save_as:
        state_patch = {save_as: res}

    return {
        "llm_content": f"计算结果：{a} {op} {b} = {res}",
        "state_patch": state_patch,
    }