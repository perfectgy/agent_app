from langchain_openai import ChatOpenAI

from app.config import (
    ZHIPU_API_KEY,
    ZHIPU_BASE_URL,
    MODEL_NAME,
)

# 主模型：面向用户的最终回答，需要流式
llm = ChatOpenAI(
    api_key=ZHIPU_API_KEY,
    base_url=ZHIPU_BASE_URL,
    model=MODEL_NAME,
    streaming=True
)

# 摘要模型：内部压缩历史，非流式，短输出
summary_llm = ChatOpenAI(
    api_key=ZHIPU_API_KEY,
    base_url=ZHIPU_BASE_URL,
    model=MODEL_NAME,
    streaming=False,
    temperature=0.2,
    max_tokens=300,
)

# 路由/规划模型：内部结构化判断，非流式，低温
router_llm = ChatOpenAI(
    api_key=ZHIPU_API_KEY,
    base_url=ZHIPU_BASE_URL,
    model=MODEL_NAME,
    streaming=False,
    temperature=0,
    max_tokens=200,
)