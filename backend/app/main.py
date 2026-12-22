from fastapi import FastAPI

app = FastAPI(
    title="Dellivery NDR Rescue API",
    description="AI-powered failed delivery recovery platform",
    version="0.1.0"
)


@app.get("/")
async def root():
    return {
        "message": "Dellivery NDR Rescue API"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy"
    }