# 发布节点
import logging
from typing import Dict, Any

from schema.state import CRAgentState
from services.git_service import post_mr_comment

logger = logging.getLogger(__name__)

def post_comment_node(state: CRAgentState) -> Dict[str, Any]:
    """
    后置执行节点：负责将汇总好的最终报告推送回代码托管平台。
    """
    logger.info("准备推送最终审查报告到代码仓库...")
    
    mr_id = state.get("mr_id")
    repo = state.get("repo_name")
    final_report = state.get("final_report", "")
    
    if not final_report:
        logger.warning("最终报告为空，跳过发布。")
        return {"error_msg": "报告为空，无法发布"}
        
    try:
        #调用git发布
        success = post_mr_comment(repo, mr_id, final_report)
        
        if success:
            logger.info("✅ 报告成功推送到 MR/PR 下！全流程圆满结束。")
            return {"error_msg": ""}
        else:
            return {"error_msg": "Git 平台 API 发布评论失败"}
            
    except Exception as e:
        logger.error(f"🚨 发布评论时发生致命错误: {e}")
        return {"error_msg": str(e)}