import logging
import asyncio
from typing import Dict, Any

from schema.state import CRAgentState
from prompts.cr_system_prompt import SUMMARY_SYSTEM_PROMPT
from services.llm_service import UnifiedLLMClient

logger = logging.getLogger(__name__)

class SummaryNodeWorker:
    """
    作为 Map-Reduce 的最后一环 (Reduce)，负责把零散的意见做全局视角的二次提炼。
    """
    def __init__(self, llm_service: UnifiedLLMClient):
        # 依赖注入底层的统一大模型客户端
        self.llm_service = llm_service

    async def __call__(self, state: CRAgentState) -> Dict[str, Any]:
        logger.info(" [Node: summary] 所有并发审查结束，启动全局智能汇总...")

        # 1. 从状态黑板中获取聚合后的所有意见列表
        # 这里的数据是由之前 Map 阶段的多个 review_single_file 节点通过 operator.add 合并而来的
        all_comments = state.get("review_comments", [])

        # 2. 极端边界处理：如果代码非常完美，或者根本没有任何文件改动
        if not all_comments:
            return {
                "final_report": "本次代码提交未发现明显问题，LGTM！",
                "should_post_comment": True
            }

        # 3. 将数组拼接成大文本，准备喂给大模型做 Context
        raw_aggregated_text = "\n\n---\n\n".join(all_comments)

        try:
            # 4. 【核心】：召唤总监级大模型进行二次提炼与去重
            # 依然使用 asyncio.to_thread 防止底层的同步网络请求卡死 FastAPI 的主事件循环
            final_report = await asyncio.to_thread(
                self.llm_service.chat_text(
                    system_prompt=SUMMARY_SYSTEM_PROMPT,
                    prompt=raw_aggregated_text
                )
            )
            # 更新到黑板：覆盖 final_report 字段，并指引下一步去发表评论
            return {
                "final_report": final_report,
                "should_post_comment": True
            }

        except Exception as e:
            # 5. 容错降级：不能因为最后一步“总结提炼”的网络超时，而导致前面 几个文件算出来的意见全部丢失
            logger.error(f" 汇总节点调用 LLM 失败: {e}")
            logger.info(f" 汇总节点提炼异常，将审核节点输出的各文件原始审查记录作为最终报告")
            
            return {
                "final_report": raw_aggregated_text,
                "should_post_comment": True
            }

# 实例化并暴露给 workflow.py 的节点使用
summary_node = SummaryNodeWorker(llm_service=UnifiedLLMClient())
