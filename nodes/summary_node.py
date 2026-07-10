import logging
from typing import Dict, Any

from schema.state import CRAgentState
from prompts.cr_system_prompt import SUMMARY_SYSTEM_PROMPT
from services.llm_service import UnifiedLLMClient

logger = logging.getLogger(__name__)

class SummaryNodeWorker:
    def __init__(self, llm_client: UnifiedLLMClient):
        self.llm_client = llm_client

    def __call__(self, state: CRAgentState) -> Dict[str, Any]:
        logger.info("🧠 [Node: summary] 所有并发审查结束，启动全局智能汇总...")

        # 1. 从状态黑板中获取所有并发节点追加进来的审查意见列表
        all_comments = state.get("review_comments", [])

        # 2. 极端边界处理：如果代码非常完美，或者全被过滤了
        if not all_comments:
            return {
                "final_report": "✅ 本次代码提交未发现明显问题，LGTM！",
                "should_post_comment": True
            }

        # 3. 将数组拼接成大文本，作为 Context 准备喂给大模型
        raw_aggregated_text = "\n\n---\n\n".join(all_comments)

        try:
            # 4. 【修复重点】：严格按照字典格式读取 Prompt 并注入动态参数
            user_prompt = SUMMARY_SYSTEM_PROMPT["user_template"].format(
                raw_aggregated_text=raw_aggregated_text
            )
            system_prompt = SUMMARY_SYSTEM_PROMPT["system"]
            
            # 5. 【修复重点】：直接传 prompt 和 system_prompt 给统一客户端
            final_report = self.llm_client.chat_text(
                prompt=user_prompt, 
                system_prompt=system_prompt
            )
            
            # 防御性校验：防备大模型由于网络抖动返回空字符串
            if not final_report:
                raise ValueError("大模型返回了空结果")

            return {
                "final_report": final_report,
                "should_post_comment": True
            }

        except Exception as e:
            # 6. 【企业级优雅降级】：大模型挂了，保底机械拼接
            logger.error(f"🚨 汇总节点调用 LLM 失败: {e}")
            logger.info("⚠️ 汇总节点提炼异常，将审核节点输出的各文件原始审查记录作为最终报告")
            fallback_report = f"## ⚠️ 自动汇总提炼异常，以下为各文件原始审查记录\n\n{raw_aggregated_text}"
            return {
                "final_report": fallback_report,
                "should_post_comment": True
            }

# 实例化暴露给 workflow
summary_node = SummaryNodeWorker(llm_client=UnifiedLLMClient())