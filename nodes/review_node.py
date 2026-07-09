import asyncio
import logging
from typing import Dict, Any

# ==========================================
# 1. 外部依赖引入 (彻底解耦)
# ==========================================
from core.config import settings
from schema.state import SingleFileState  # 【响应优化】移至专门的 schema 目录
from prompts.cr_system_prompt import CR_EXPERT_SYSTEM_PROMPT
from services.llm_service import UnifiedLLMClient

logger = logging.getLogger(__name__)

# ==========================================
# 2. 单文件审查并发节点 (Class-based Worker)
# ==========================================
class ReviewFileNodeWorker:
    """
    【架构大跃进】：使用面向对象 (OOP) 封装 Node。
    消灭了全局变量，支持依赖注入，方便编写 Mock 单元测试。
    """
    def __init__(self, llm_service: UnifiedLLMClient):
        # 1. 依赖注入大模型客户端 (解耦底层 Service)
        self.llm_service = llm_service
        
        # 2. 【响应优化】从全局配置读取并发数，限制模型调用并发
        max_concurrency = settings.MAX_CONCURRENCY
        self.semaphore = asyncio.Semaphore(max_concurrency)

    async def __call__(self, state: dict) -> Dict[str, Any]:
        """
        实现 __call__ 魔术方法，使该类的实例变成一个 Callable (可调用对象)。
        这样就可以像普通函数一样无缝注册到 LangGraph 的 builder.add_node 中。
        """
        # 1. 运行时强校验（Pydantic 模型已在 schema 层定义）
        try:
            validated_state = SingleFileState(**state)
            filename = validated_state.filename
            content = validated_state.content
        except Exception as e:
            return {"review_comments": [f"### `{state.get('filename', 'Unknown')}`\n 内部数据结构解析错误"]}

        # 2. 并发控制与业务调用
        try:
            # 巧妙利用实例内的信号量进行限流
            async with self.semaphore:
                logger.info(f"准备审查文件: {filename} ...")
                
                # 同步方法扔进后台线程池，防止阻塞主异步事件循环
                comment = await asyncio.to_thread(
                    self.llm_service.chat_text,
                    prompt_config=CR_EXPERT_SYSTEM_PROMPT,
                    filename=filename,
                    content=content
                )
                
                # 返回状态差量，交由黑板上的 operator.add 归约聚合
                return {"review_comments": [f"### `{filename}`\n{comment}"]}
                
        except Exception as e:
            logger.error(f" 审查文件 {filename} 失败: {str(e)}")
            return {"review_comments": [f"### `{filename}`\n 自动审查遭遇异常，请人工复核 (Error: {str(e)})"]}

# ==========================================
# 3. 实例化并暴露给工作流
# ==========================================
# 在 workflow.py 中，你只需要引入这个 review_file_node 即可
# builder.add_node("review_single_file", review_file_node)  #review_single_file是给节点review_file_node起的名字
review_file_node = ReviewFileNodeWorker(llm_service=UnifiedLLMClient())
