import logging
from langgraph.graph import StateGraph, START, END
from schema.state import CRAgentState
from core.database import get_checkpointer
from nodes.fetch_node import fetch_diff_node
from nodes.review_node import review_file_node
from nodes.summary_node import summary_node
from nodes.post_node import post_comment_node
from routers.route_to_parall import route_to_parallel_reviews

logger = logging.getLogger(__name__)

def check_if_need_comment(state: CRAgentState) -> str:
    """内部小路由：判断 summary 结束后，是否需要去发评论"""
    state = CRAgentState
    state = CRAgentState
    if state.get("should_post_comment") and state.get("final_report"):
        return "post"
    return "end"


def build_cr_app():
    """
    编排：将分散的 Node 和 Router 组装成有向图 (DAG)
    """    
    builder = StateGraph(CRAgentState)

    # 注册节点
    builder.add_node("fetch_diff", fetch_diff_node)
    builder.add_node("review_single_file", review_file_node)
    builder.add_node("summary", summary_node)
    builder.add_node("post_comment", post_comment_node)

    # 编排边
    # 1. 入口：开始 -> 提取并过滤 Diff
    builder.add_edge(START, "fetch_diff")

    # 2. Map 阶段 (Fan-out)：提取完毕后，进入并发条件分发
    builder.add_conditional_edges(
        "fetch_diff",
        route_to_parallel_reviews,
        # 告诉引擎，这个路由函数可能会把数据派发给以下两个节点之一
        ["review_single_file", "summary"] 
    )

    # 3. Reduce 阶段 (Fan-in)：所有单文件审查并发结束后 -> 自动流向汇总节点
    # （LangGraph 底层会自动等待所有 review_single_file 结束，并执行 operator.add 聚合后，再放行）
    builder.add_edge("review_single_file", "summary")

    # 4. 结尾路由：汇总完成后 -> 决定发评论还是结束
    builder.add_conditional_edges(
        "summary",
        check_if_need_comment,
        {
            "post": "post_comment",
            "end": END
        }
    )

    # 5. 出口：评论发布完成 -> 结束
    builder.add_edge("post_comment", END)

    # 编译图并接入 Postgres 状态持久化
    checkpointer = get_checkpointer()
    graph = builder.compile(checkpointer=checkpointer)
    logger.info("CR Agent 状态图编译完成，已成功接入 Postgres 持久化底座！")
    return graph


# 全局暴露单例，供 FastAPI 导入使用
cr_agent_app = build_cr_app()