import logging
import asyncio
from langgraph.graph import StateGraph, START, END
from schema.state import CRAgentState
from core.database import get_async_checkpointer
from nodes.fetch_node import fetch_diff_node
from nodes.review_node import review_file_node
from nodes.summary_node import summary_node
from nodes.post_node import post_comment_node
from routers.route_to_parall import route_to_parallel_reviews

logger = logging.getLogger(__name__)

def check_if_need_comment(state: CRAgentState) -> str:
    '''内部小路由：判断 summary 结束后，是否需要去发评论'''
    if state.get("should_post_comment") and state.get("final_report"):
        return "post"
    return "end"

async def build_cr_app():
    """异步构建图"""
    builder = StateGraph(CRAgentState)

    builder.add_node("fetch_diff", fetch_diff_node)
    builder.add_node("review_single_file", review_file_node)
    builder.add_node("summary", summary_node)
    builder.add_node("post_comment", post_comment_node)

    builder.add_edge(START, "fetch_diff")
    builder.add_conditional_edges(
        "fetch_diff",
        route_to_parallel_reviews,
        ["review_single_file", "summary"]
    )
    builder.add_edge("review_single_file", "summary")
    builder.add_conditional_edges(
        "summary",
        check_if_need_comment,
        {"post": "post_comment", "end": END}
    )
    builder.add_edge("post_comment", END)

    checkpointer = await get_async_checkpointer()
    graph = builder.compile(checkpointer=checkpointer)
    logger.info("CR Agent 状态图编译完成，已成功接入 Postgres 持久化底座！")
    return graph

# 全局单例，延迟初始化
_cr_agent_app = None

async def get_cr_agent_app():
    """获取图实例（异步单例）"""
    global _cr_agent_app
    if _cr_agent_app is None:
        _cr_agent_app = await build_cr_app()
    return _cr_agent_app
