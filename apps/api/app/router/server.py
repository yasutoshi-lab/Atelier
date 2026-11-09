"""vLLM サーバーの状態（設計 7 節の GET /api/server/status）。画面のヘッダーが 5 秒ごとに読む。"""

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.deps import AppSettings, CurrentUser, DbSession
from app.db.enums import ACTIVE_JOB_STATUSES
from app.db.models import Job
from app.service.server import ServerStatus, server_status
from app.worker.vllm_client import VllmClient

router = APIRouter(prefix="/api/server", tags=["server"])


@router.get("/status")
async def get_status(_user: CurrentUser, db: DbSession, settings: AppSettings) -> ServerStatus:
    queue_length = await db.scalar(
        select(func.count()).select_from(Job).where(Job.status.in_(ACTIVE_JOB_STATUSES))
    )
    async with VllmClient(settings.VLLM_URL) as client:
        return await server_status(
            client, settings.VLLM_INFO_FILE, settings.VLLM_URL, queue_length=queue_length or 0
        )
