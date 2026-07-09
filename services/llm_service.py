# 封装 OpenAI/LiteLLM 的底层调用逻辑
from core.config import settings
from openai import OpenAI
import logging 
logger = logging.getLogger(__name__)

class UnifiedLLMClient:
    """
    统一大模型通信底座 (LLM / VLM Client)
    """
    def __init__(self, base_url=None, api_key=None, model_name=None, temperature=None):
        
        # 自动路由到底座配置 (优先使用传入的动态参数，如果没有则读取 settings 兜底)
        self.base_url = settings.TEXT_LLM_URL
        self.api_key = settings.TEXT_LLM_KEY
        self.model_name = settings.TEXT_MODEL_NAME

        self.client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
        )

    def chat_text(self, prompt: str, system_prompt: str = "") -> str:
        try:
            logger.info(f"[LLM Client] 正在请求模型: {self.model_name}")
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature  
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"[LLM Client] 文本请求异常: {e}")
            return ""
    

