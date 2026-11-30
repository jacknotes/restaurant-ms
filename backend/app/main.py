"""FastAPI 应用入口。

路由注册 + 后台任务（超时取消/掉单补偿）。
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import get_settings
from .db.session import get_engine
from .routers import auth, greeting, kds, menu, orders, payments, setup, tables
from .tasks.scheduler import start_background_tasks, stop_background_tasks

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_engine()  # 启动时校验数据库连通
    tasks = start_background_tasks()
    yield
    stop_background_tasks(tasks)


app = FastAPI(title="restaurant-ms API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(greeting.router)
app.include_router(auth.router)
app.include_router(setup.router)
app.include_router(tables.router)
app.include_router(menu.router)
app.include_router(orders.router)
app.include_router(kds.router)
app.include_router(payments.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
