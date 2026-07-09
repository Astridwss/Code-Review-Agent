import logging
import uvicorn
from fastapi import FastAPI, BackgroundTasks, HTTPException
from schema.request_models import GitWebhookPayload
from workflow import cr_agent_app

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


app = FastAPI(title="AI Code Review 中台" ,description="基于 LangGraph + 大模型驱动的自动化代码审查 Agent 平台", version="1.0.0")


def run_agent_in_background(mr_id: str, repo_name: str):
    """
    被 FastAPI 扔进后台线程池执行的真正业务流。
    """
    logger.info(f"🚀 [后台任务启动] 开始为仓库 {repo_name} 的 MR: {mr_id} 执行自动化审查...")
    
    # 构造图流转的初始状态黑板
    initial_state = {
        "mr_id": mr_id,
        "repo_name": repo_name,
        "raw_diff": "",
        "clean_file_diffs": [],
        "review_comments": [],
        "final_report": "",
        "should_post_comment": False,
        "error_msg": ""
    }
    
    # 【核心】：为每次 MR 生成唯一的 thread_id，接入 Postgres 持久化隔离
    # 这样就算图执行到一半服务重启，下次也能拿着这个 id 续跑
    config = {
        "configurable": {
            "thread_id": f"thread_{repo_name}_{mr_id}"
        }
    }
    
    try:
        final_state = cr_agent_app.invoke(initial_state, config=config)
        logger.info(f"[后台任务完成] MR: {mr_id} 审查流程圆满结束！是否存在异常: {final_state.get('error_msg') or '无'}")
    except Exception as e:
        logger.error(f"[后台任务崩溃] MR: {mr_id} 执行流转时发生致命异常: {e}")


@app.post("/webhook/cr", summary="GitLab/GitHub 代码审查触发接口")
async def handle_cr_webhook(payload: GitWebhookPayload, background_tasks: BackgroundTasks):
    """
    核心网关：接收 MR 变动事件，瞬间返回，后台异步审代码。
    """
    logger.info(f"收到 Webhook 请求: {payload.object_kind} - {payload.action}")
    
    # 1. 简单的业务过滤：只有新建 MR 或更新代码时，才需要触发审查
    if payload.object_kind != "merge_request" or payload.action not in ["open", "update"]:
        return {"message": "Ignored action. 只有新建或更新 MR 才触发审查。"}
        
    # 2. 将耗时的 Agent 流转图塞入 FastAPI 的后台任务队列
    background_tasks.add_task(
        run_agent_in_background, 
        mr_id=payload.merge_request_id, 
        repo_name=payload.project_id
    )
    
    return {
        "status": "success",
        "message": f"AI 审查任务已放入后台队列，正准备处理 {payload.project_id} 的 MR {payload.merge_request_id}",
    }


@app.get("/health", summary="系统健康探活接口")
def health_check():
    """供 K8s 或 Nginx 轮询，判断服务是否存活"""
    return {"status": "up", "service": "cr-agent-platform"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)