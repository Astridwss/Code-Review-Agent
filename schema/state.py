# 定义 CRAgentState 和 SingleFileState (状态黑板)# ========== 1. 定义全局状态黑板 ==========
from typing import TypedDict, Annotated, List
import operator
from pydantic import BaseModel, Field

class CRAgentState(TypedDict):
    '''
    全局状态黑板，用于存储和传递数据
    '''
    mr_id: str
    repo_name: str
    
    # 使用 Annotated 搭配规约器，定义如何更新状态
    raw_diff: str 
    #fetch diff节点核心：支持多并发节点将diff安全地追加到同一个列表
    clean_file_diffs: List[dict]  # 用于 Map-Reduce 的多文件拆分
    
    # review节点核心：支持多并发节点将评论安全地追加到同一个列表
    review_comments: Annotated[list[str], operator.add] 
    
    final_report: str 
    error_msg: Annotated[str, lambda old, new: new] 
    should_post_comment: Annotated[bool, lambda old, new: new]

class SingleFileState(BaseModel):
    '''
    单文件状态黑板，用于存储和传递单个文件的数据
    '''
    filename: str = Field(..., description="被审查的文件名")
    content: str = Field(..., description="文件的 Diff 内容")