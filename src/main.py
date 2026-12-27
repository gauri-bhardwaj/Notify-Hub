from fastapi import FastAPI
from src.api.notification_routes import router as notification_router

app = FastAPI(title="NotifyHub")
app.include_router(notification_router)


@app.get("/")
async def home() -> dict[str, str]:
    return {"message": "Welcome to NotifyHub!"}


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "healthy"}