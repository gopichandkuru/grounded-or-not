from fastapi import FastAPI
from app.api.routes import router

app = FastAPI(
    title="Grounded or Not API",
    description="A transparent, deterministic baseline for checking answer claims against reference text.",
    version="1.0.0",
)
app.include_router(router, prefix="/api/v1")
