# 封装 GitLab/GitHub 的 API 调用 (获取 Diff、发评论)
import logging
import requests
from typing import List, Dict, Any
from core.token_manager import token_manager
from core.config import settings

logger = logging.getLogger(__name__)


# ==========================================
# 1. 获取 Diff 服务
def get_mr_diff(repo_id: str, mr_id: str) -> List[Dict[str, str]]:
    """
    统一暴露给上层 Node 的接口。底层根据配置自动路由到 GitLab 或 GitHub。
    返回格式统一为: [{"filename": "xxx.py", "content": "@@ -1,4..."}, ...]
    """
    logger.info(f"[GitService] 正在从 {settings.GIT_PROVIDER.upper()} 请求仓库 {repo_id} MR/PR {mr_id} 的 Diff...")
    
    try:
        if settings.GIT_PROVIDER == "github":
            return _get_github_diff_real(repo_id, mr_id)

        elif settings.GIT_PROVIDER == "gitlab":
            return _get_gitlab_diff_real(repo_id, mr_id)

        else:
            raise ValueError(f"选择正确的代码托管平台: {settings.GIT_PROVIDER}")
            
    except Exception as e:
        logger.warning(f"真实 API 调用失败。报错: {e}")


# --- GitHub  (Redis 集成动态令牌池) ---
def _get_github_diff_real(repo_id: str, pr_number: str) -> List[Dict[str, str]]:
    # 【高能预警】：必须在函数内部实时调用！
    # 这样每次有并发请求打到这个函数时，都会向 Redis 申请一个新的 Token
    current_token = token_manager.get_next_token()
    
    headers = {
        # 使用刚刚拿到的、属于这次并发请求的专属 Token
        "Authorization": f"Bearer {current_token}",
        "Accept": "application/vnd.github.v3.diff" 
    }
    url = f"{settings.GITHUB_API_URL}/repos/{repo_id}/pulls/{pr_number}"
    
    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    
    raw_diff_text = response.text
    return _parse_github_raw_diff(raw_diff_text)

# --- GitLab ---
def _get_gitlab_diff_real(repo_id: str, mr_id: str) -> List[Dict[str, str]]:
    current_token = token_manager.get_next_token()

    headers = {"PRIVATE-TOKEN":current_token}
    # 注意：GitLab 项目 ID 如果带斜杠需要 URL 编码
    url = f"{settings.GITLAB_API_URL}/projects/{repo_id.replace('/', '%2F')}/merge_requests/{mr_id}/changes"
    
    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    
    changes = response.json().get("changes", [])
    return [{"filename": c.get("new_path"), "content": c.get("diff")} for c in changes]


# --- GitHub 简单 Diff 解析器 ---
def _parse_github_raw_diff(raw_text: str) -> List[Dict[str, str]]:
    files, current_filename, current_content = [], "", []
    for line in raw_text.split('\n'):
        if line.startswith("diff --git"):
            if current_filename:
                files.append({"filename": current_filename, "content": "\n".join(current_content)})
            current_filename = line.split(" b/")[-1]
            current_content = [line]
        else:
            current_content.append(line)
    if current_filename:
        files.append({"filename": current_filename, "content": "\n".join(current_content)})
    return files


# ==========================================
# 2. 发布评论服务
# ==========================================
def post_mr_comment(repo_id: str, mr_id: str, comment: str) -> bool:
    """调用 API 在对应的 MR/PR 下发表审查结论"""
    logger.info(f"[GitService] 正在将最终报告推送到 {settings.GIT_PROVIDER.upper()} 的 {repo_id} MR/PR {mr_id}...")
    
    try:
        if settings.GIT_PROVIDER == "gitlab":
            headers = {"PRIVATE-TOKEN": settings.GITLAB_TOKEN}
            url = f"{settings.GITLAB_API_URL}/projects/{repo_id.replace('/', '%2F')}/merge_requests/{mr_id}/notes"
            
        elif settings.GIT_PROVIDER == "github":
            # 发评论同样消耗 API 额度，所以这里也要实时向令牌池拿新 Token！
            current_token = token_manager.get_next_token()
            headers = {
                "Authorization": f"Bearer {current_token}", 
                "Accept": "application/vnd.github.v3+json"
            }
            url = f"{settings.GITHUB_API_URL}/repos/{repo_id}/issues/{mr_id}/comments"
        else:
             raise ValueError(f"不支持的代码托管平台: {settings.GIT_PROVIDER}")
             
        payload = {"body": comment}
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        
        logger.info(f"成功发布评论！")
        return True
        
    except Exception as e:
        logger.error(f"[GitService] 发布评论失败: {e}")
        return False