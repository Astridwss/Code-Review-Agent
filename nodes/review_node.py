import logging
import threading
from typing import Dict, Any

from core.config import config
from schema.state import SingleFileState
from prompts.cr_system_prompt import CR_EXPERT_SYSTEM_PROMPT
from services.llm_service import UnifiedLLMClient

logger = logging.getLogger(__name__)

class ReviewFileNodeWorker:
    def __init__(self, llm_client: UnifiedLLMClient):
        self.llm_client = llm_client
        max_concurrency = getattr(config, "MAX_CONCURRENCY", 5)
        self.semaphore = threading.Semaphore(max_concurrency)

    def __call__(self, state: dict) -> Dict[str, Any]:
        try:
            validated_state = SingleFileState(**state)
            filename = validated_state.filename
            content = validated_state.content
        except Exception as e:
            return {"review_comments": [f"### `{state.get('filename', 'Unknown')}`\n⚠️ 内部数据结构解析错误"]}

        try:
            with self.semaphore:
                logger.info(f"🧠 准备审查文件: {filename} ...")
                
                # 动态填充占位符
                user_prompt = CR_EXPERT_SYSTEM_PROMPT["user_template"].format(filename=filename, content=content)
                system_prompt = CR_EXPERT_SYSTEM_PROMPT["system"]
                
                # 【修复重点】：直接传 prompt 和 system_prompt，去掉旧版的 prompt_config
                comment = self.llm_client.chat_text(prompt=user_prompt, system_prompt=system_prompt)
                
                return {"review_comments": [f"### `{filename}`\n{comment}"]}
                
        except Exception as e:
            logger.error(f"🚨 审查文件 {filename} 失败: {str(e)}")
            return {"review_comments": [f"### `{filename}`\n⚠️ 自动审查遭遇异常 ({str(e)})"]}

review_file_node = ReviewFileNodeWorker(llm_client=UnifiedLLMClient())