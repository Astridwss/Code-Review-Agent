from typing import List
import logging
from langgraph.constants import Send
from schema.state import CRAgentState

logger = logging.getLogger(__name__)

def route_to_parallel_reviews(state: CRAgentState) -> List[Send]:
    """
    动态路由控制器：根据黑板上的 clean_file_diffs，Send API瞬间扇出 (Fan-out) 并发任务。
    
    架构意义：这里只做流程走向的判断（Control Flow），不包含任何数据处理，
    完美剥离于 Node 和 Service 之外。
    """
    files = state.get("clean_file_diffs", [])
    
    if not files or state.get("error_msg"):
        logger.warning("无有效代码文件需要审查或上游报错，直接路由到 summary 节点。")
        return ["summary"]
    
    logger.info(f"🚀 [Router] 触发 Map-Reduce！动态分发 {len(files)} 个并行审查任务...")
    
    # 组装并发任务并发给真正的 worker 节点
    return [
        Send("review_single_file", {"filename": f["filename"], "content": f["content"]})
        for f in files
    ]

'''
1. 读黑板与切分（路由函数的职责）
我们不会把几十万字的巨型黑板直接扔给大模型。
在路由函数 route_to_parallel_reviews 中，我们读取了全局黑板上的 clean_file_diffs 列表，然后用 LangGraph 的 Send API，把这个大列表“切成了无数个只有 filename 和 content 的小纸条”。
'''