import logging
import httpx
from openai import OpenAI
from core.config import config

logger = logging.getLogger(__name__)

class UnifiedLLMClient:
    """
    统一大模型通信底座 (LLM / VLM Client) —— 原生 OpenAI 兼容协议版
    """
    def __init__(self, base_url=None, api_key=None, model_name=None, temperature=None):
        
        # 1. 自动路由到底座配置
        self.base_url = base_url or getattr(config, "TEXT_LLM_URL", "")
        self.api_key = api_key or getattr(config, "TEXT_LLM_KEY", "")
        self.model_name = model_name or getattr(config, "TEXT_MODEL_NAME", "qwen-max")
        
        self.temperature = temperature if temperature is not None else 0.1

        # 2. 收集并组装自定义 Headers
        custom_headers = {}
        if getattr(config, "SYSTEM_CODE", None):
            custom_headers["x-system-code"] = config.SYSTEM_CODE

        #绕过代理
        http_client = httpx.Client(trust_env=False)

        # 3. 实例化原生 OpenAI 客户端
        self.client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            http_client=http_client,  # <--- 彻底消灭 502 的关键钥匙！
            default_headers=custom_headers if custom_headers else None
        )

    def chat_text(self, prompt: str, system_prompt: str = "") -> str:
        """
        发送文本聊天请求 (支持动态适配 System Prompt)
        """
        messages = []
        
        # 只有当传入了 system_prompt 时，才添加 system 角色
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
            
        messages.append({"role": "user", "content": prompt})

        try:
            logger.info(f"[LLM Client] 正在请求模型: {self.model_name}")
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=self.temperature
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"[LLM Client] ❌ 文本请求异常: {str(e)}")
            return ""