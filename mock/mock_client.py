import httpx
from openai import OpenAI

def test_simple_request():
    http_client = httpx.Client(trust_env=False)
    client = OpenAI(
        api_key="dummy-key",
        base_url="http://192.168.0.80:8020/v1",
        http_client=http_client
    )
    
    response = client.chat.completions.create(
        model="Qwen/Qwen3.6-35B-A3B-GPTQ-Int8",
        messages=[{"role": "user", "content": "hi"}]
        # 去掉 max_tokens=10 的限制，让它自由输出
    )
    # 【核心排错】：打印完整的原始 JSON 响应，看看里面到底装了啥！
    print(response.model_dump_json(indent=2))

if __name__ == "__main__":
    test_simple_request()