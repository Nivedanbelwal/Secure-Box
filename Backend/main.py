# backend/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from summarize import router as summarize_router

app = FastAPI(title="SecureBox API", version="1.0")

# Enable CORS for frontend (React)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message": "SecureBox API running 🚀"}

# Include summarize route
app.include_router(summarize_router, prefix="/api")

# Dummy run endpoints to make frontend work
SUBMISSIONS = {}

@app.post("/api/submit")
def submit_code(payload: dict):
    import uuid
    sid = str(uuid.uuid4())
    SUBMISSIONS[sid] = {
        "status": "COMPLETED",
        "result": {
            "verdict": "OK",
            "stdout": "Hello, World!\n",
            "stderr": "",
            "execution_time": 42
        }
    }
    return {"submission_id": sid}

@app.get("/api/status/{sid}")
def get_status(sid: str):
    return SUBMISSIONS.get(sid, {"status": "PENDING"})
