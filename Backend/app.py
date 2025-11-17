"""
SecureBox Backend API (Flask)

Features:
- Secure sandboxed code execution (via SandboxWorker)
- Auto code summarization and safety score (Gemini + Static Analysis via REST)
- Manual summarization endpoint
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import logging
import uuid
from datetime import datetime
from dotenv import load_dotenv
from sandbox_worker import SandboxWorker
from summarize import summarize_code  # uses working REST Gemini version internally

# ---------------------------------------------------------
#  Environment + Setup
# ---------------------------------------------------------
load_dotenv()  # loads .env file automatically
app = Flask(__name__)
CORS(app)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------
#  Gemini API Key (from .env)
# ---------------------------------------------------------
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    logger.warning("⚠️ GEMINI_API_KEY not found in .env — using local static summarizer only.")
else:
    logger.info("✅ GEMINI_API_KEY loaded successfully.")

# ---------------------------------------------------------
#  Upload + Submissions
# ---------------------------------------------------------
UPLOAD_FOLDER = "submissions"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

sandbox_worker = SandboxWorker()
submissions = {}

# ---------------------------------------------------------
#  Routes
# ---------------------------------------------------------
@app.route("/")
def index():
    """Root endpoint: shows basic API info."""
    return jsonify({
        "message": "🛡️ SecureBox Backend API",
        "version": "1.3.0",
        "endpoints": {
            "health": "/api/health",
            "submit": "/api/submit",
            "summarize": "/api/summarize"
        },
        "gemini_enabled": bool(api_key)
    })


@app.route("/api/health")
def health_check():
    """Used for service health check."""
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": "SecureBox Backend",
        "gemini_enabled": bool(api_key)
    })


# ---------------------------------------------------------
#  Code Execution Route
# ---------------------------------------------------------
@app.route("/api/submit", methods=["POST"])
def submit_code():
    """Handle code submission + automatic summarization."""
    try:
        data = request.get_json()
        if not data or "code" not in data:
            return jsonify({"error": "No code provided"}), 400

        code = data["code"]
        language = data.get("language", "python")
        stdin = data.get("stdin", "")

        submission_id = str(uuid.uuid4())
        logger.info(f"📥 Submission received (ID={submission_id}, lang={language})")

        # Step 1: Execute in sandbox
        result = sandbox_worker.execute_code(code, language, stdin)

        # Step 2: Generate summary + safety score (Gemini REST)
        try:
            summary_data = summarize_code(code, language)
            result.update({
                "summary": summary_data.get("summary", "Summary unavailable."),
                "safety_score": summary_data.get("safety_score", 0),
                "summary_source": summary_data.get("source", "local_static")
            })
        except Exception as e:
            logger.error(f"Summarizer failed: {e}")
            result.update({
                "summary": "Summary unavailable.",
                "safety_score": 0,
                "summary_source": "error"
            })

        # Save submission
        submissions[submission_id] = {
            "id": submission_id,
            "code": code,
            "language": language,
            "stdin": stdin,
            "result": result,
            "timestamp": datetime.now().isoformat(),
            "status": "completed"
        }

        return jsonify({
            "submission_id": submission_id,
            "status": "completed",
            "result": result,
            "timestamp": datetime.now().isoformat()
        })

    except Exception as e:
        logger.error(f"Error processing submission: {e}")
        return jsonify({"error": "Internal server error"}), 500


# ---------------------------------------------------------
#  Submission Status Route
# ---------------------------------------------------------
@app.route("/api/status/<submission_id>", methods=["GET"])
def get_submission_status(submission_id):
    """Return stored submission results."""
    sub = submissions.get(submission_id)
    if not sub:
        return jsonify({"error": "Submission not found"}), 404
    return jsonify(sub)


# ---------------------------------------------------------
#  Manual Summarization Route
# ---------------------------------------------------------
@app.route("/api/summarize", methods=["POST"])
def summarize_endpoint():
    """Generate summary + safety score manually."""
    try:
        data = request.get_json()
        code = data.get("code", "")
        language = data.get("language", "python")

        summary_data = summarize_code(code, language)
        return jsonify(summary_data)

    except Exception as e:
        logger.error(f"Summarization error: {e}")
        return jsonify({"summary": "Error generating summary", "safety_score": 0}), 500


# ---------------------------------------------------------
#  Run Server
# ---------------------------------------------------------
if __name__ == "__main__":
    if api_key:
        logger.info("✅ Gemini API integration active via REST.")
    else:
        logger.warning("⚠️ Running in static-only mode (Gemini disabled).")

    app.run(debug=True, host="0.0.0.0", port=5000)
