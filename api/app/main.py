from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    accounts,
    admin,
    agents,
    auth,
    dashboard,
    faq,
    notifications,
    personas,
    plans,
    progress,
    risks,
    sessions,
    task_requests,
    teams,
)
from app.config import settings


@asynccontextmanager
async def lifespan(app):
    from app.services.scheduler import start_scheduler, stop_scheduler
    start_scheduler()
    try:
        yield
    finally:
        await anyio.to_thread.run_sync(stop_scheduler)


app = FastAPI(title=settings.APP_NAME, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(teams.router, prefix=settings.API_V1_PREFIX)
app.include_router(plans.taskbooks_router, prefix=settings.API_V1_PREFIX)
app.include_router(plans.plan_router, prefix=settings.API_V1_PREFIX)
app.include_router(agents.router, prefix=settings.API_V1_PREFIX)
app.include_router(sessions.router, prefix=settings.API_V1_PREFIX)
app.include_router(personas.router, prefix=settings.API_V1_PREFIX)
app.include_router(faq.faq_router, prefix=settings.API_V1_PREFIX)
app.include_router(dashboard.dashboard_router, prefix=settings.API_V1_PREFIX)
app.include_router(progress.progress_router, prefix=settings.API_V1_PREFIX)
app.include_router(admin.admin_router, prefix=settings.API_V1_PREFIX)
app.include_router(accounts.router, prefix=settings.API_V1_PREFIX)
app.include_router(risks.router, prefix=settings.API_V1_PREFIX)
app.include_router(notifications.router, prefix=settings.API_V1_PREFIX)
app.include_router(task_requests.router, prefix=settings.API_V1_PREFIX)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "version": "0.1.0"}
