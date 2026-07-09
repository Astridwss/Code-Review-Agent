from pydantic import BaseModel

class GitWebhookPayload(BaseModel):
    """
    接收来自 GitLab / GitHub 的 Webhook 推送数据。
    真实生产中，这个模型需要根据 GitLab/GitHub 的原生 JSON 结构进行详细字段映射。
    这里做核心字段的简化演示。
    """
    object_kind: str = "merge_request"
    project_id: str         # 仓库 ID 或名称，例如 "frontend/web-app"
    merge_request_id: str   # MR 的内部 ID，例如 "MR-1024"
    action: str             # 动作，例如 "open", "update", "merge"
