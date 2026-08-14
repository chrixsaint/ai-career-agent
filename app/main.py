from fastapi import FastAPI

from .api.routers import dashboard, jobs, system

app = FastAPI()

app.include_router(system.router)
app.include_router(dashboard.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
