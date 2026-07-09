# 只做三件事：从黑板（State）拿参数 -> 调 Service -> 把结果写回黑板（State）。
from schema.state import CRAgentState
from services.git_service import get_mr_diff
from utils.filter_rules import FileFilterRule

def fetch_diff_node(state: CRAgentState):
    """从 Git API 获取 diff，写入黑板"""
    mr_id = state["mr_id"]
    repo = state["repo_name"]
    
    try:
        # 解耦：具体的 API 调用细节被屏蔽在 service 层
        raw_diff_list = get_mr_diff(mr_id, repo)  
        
        # 【架构重构】：将过滤的具体逻辑委托给 utils/filter_rules 模块
        clean_files = [
            f for f in raw_diff_list 
            if FileFilterRule.is_valid(f["filename"])
        ]
        
        return {
            "raw_diff": str(raw_diff_list), # 存个底
            "clean_file_diffs": clean_files, 
            "error_msg": ""                
        }
    except Exception as e:
        return {"error_msg": str(e)}