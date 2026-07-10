import logging
import asyncio
import uvicorn
from fastapi import FastAPI, BackgroundTasks, Request, HTTPException
from workflow import get_cr_agent_app

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI Code Review 中台",
    description="基于 LangGraph + 大模型驱动的自动化代码审查 Agent 平台",
    version="1.0.0"
)


async def run_agent_in_background(mr_id: str, repo_name: str):
    """
    异步后台任务：执行 CR Agent 审查流程。
    """
    logger.info(f"🚀 [后台任务启动] 开始为仓库 {repo_name} 的 MR/PR: {mr_id} 执行自动化审查...")

    # 获取异步初始化的图实例
    cr_agent_app = await get_cr_agent_app()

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

    # 为每次 MR 生成唯一的 thread_id，接入 Postgres 持久化隔离
    config = {
        "configurable": {
            "thread_id": f"thread_{repo_name.replace("/", "_")}_{mr_id}"
        }
    }

    try:
        final_state = await cr_agent_app.ainvoke(initial_state, config=config)
        logger.info(
            f"[后台任务完成] MR/PR: {mr_id} 审查流程结束！"
            f"异常: {final_state.get('error_msg') or '无'}"
        )
    except Exception as e:
        logger.error(f"[后台任务崩溃] MR/PR: {mr_id} 执行流转时发生致命异常: {e}")
        import traceback
        logger.error(f"完整堆栈:\n{traceback.format_exc()}")


@app.post("/webhook/cr", summary="GitLab/GitHub 代码审查触发接口")
async def handle_cr_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    核心网关：接收 MR/PR 变动事件，瞬间返回 200，后台异步执行审查。
    使用 Request 动态接管所有 Payload，彻底消灭 422 格式报错。
    """
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON format")

    logger.info("收到 Webhook 请求数据，正在解析来源...")

    mr_id = None
    repo_name = None
    action = None

    # 场景 A: GitHub Payload 解析
    if "pull_request" in payload:
        action = payload.get("action")
        if action not in ["opened", "synchronize", "reopened"]:
            return {
                "message": f"Ignored GitHub action: {action}. 只有新建或更新代码才审查。"
            }
        mr_id = str(payload.get("number"))
        repo_name = payload.get("repository", {}).get("full_name")
        logger.info(f"识别为 GitHub 请求 -> 仓库: {repo_name}, PR编号: {mr_id}, 动作: {action}")

    # 场景 B: GitLab Payload 解析
    elif payload.get("object_kind") == "merge_request":
        action = payload.get("object_attributes", {}).get("action")
        if action not in ["open", "update", "reopen"]:
            return {"message": f"Ignored GitLab action: {action}."}
        mr_id = str(payload.get("object_attributes", {}).get("iid"))
        repo_name = payload.get("project", {}).get("path_with_namespace")
        logger.info(f"识别为 GitLab 请求 -> 仓库: {repo_name}, MR编号: {mr_id}, 动作: {action}")

    # 未知来源拦截
    else:
        return {"message": "未知格式的 Webhook 推送，已忽略。"}

    # 安全校验
    if not mr_id or not repo_name:
        logger.error(f"提取仓库信息失败！Payload: {payload}")
        raise HTTPException(status_code=400, detail="无法从 payload 中提取仓库名称或 PR 编号")

    # 将耗时的 Agent 流转图塞入 FastAPI 的后台任务队列
    background_tasks.add_task(
        run_agent_in_background,
        mr_id=mr_id,
        repo_name=repo_name
    )

    return {
        "status": "success",
        "message": f"🤖 AI 审查任务已放入后台队列，正准备处理 {repo_name} 的 PR/MR {mr_id}",
    }


@app.get("/health", summary="系统健康探活接口")
def health_check():
    """供 K8s 或 Nginx 轮询，判断服务是否存活。"""
    return {"status": "up", "service": "cr-agent-platform"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)