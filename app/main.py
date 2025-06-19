import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .api.shloka import router as shloka_router  # <- ADD THIS IMPORT

# Load environment variables from a .env file if present
load_dotenv()

# Determine allowed origins for CORS
origins_setting = os.getenv("ALLOWED_ORIGINS", "*")
if origins_setting.strip() == "*":
    ALLOWED_ORIGINS = ["*"]
else:
    ALLOWED_ORIGINS = [o.strip() for o in origins_setting.split(",") if o.strip()]

app = FastAPI(
    title="Gita AI API",
    description="World’s best Bhagavad Gita API with AI-powered wisdom",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(shloka_router)  # <- ADD THIS LINE

@app.get("/")
async def root():
    return {"message": "Welcome to Gita AI API! 🚀"}

if __name__ == "__main__":
    import os, uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
