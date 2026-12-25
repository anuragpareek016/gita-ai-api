import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.shloka import router as shloka_router  # ✅ updated path for Docker


# Handle CORS
origins_setting = os.getenv("ALLOWED_ORIGINS", "*")
ALLOWED_ORIGINS = ["*"] if origins_setting.strip() == "*" else [o.strip() for o in origins_setting.split(",") if o.strip()]

# App instance
app = FastAPI(
    title="Gita AI API",
    description="World’s best Bhagavad Gita API with AI-powered wisdom",
    version="0.1.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    # Browsers reject credentialed CORS with a wildcard origin; only
    # allow credentials when explicit origins are configured.
    allow_credentials=ALLOWED_ORIGINS != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(shloka_router)

@app.get("/")
async def root():
    return {"message": "Welcome to Gita AI API! 🚀"}

# This will only be used for local dev, not in container
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=True)