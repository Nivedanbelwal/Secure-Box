"""
summarize.py
-------------
Stable Gemini summarizer using REST API (no SDK issues)
 Works with all Gemini models
 Matches working JS project behavior
"""

import os
import json
import logging
import re
import requests
from static_analyzer import analyze_code
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

def summarize_code(code: str, language: str = "python"):
    if not code.strip():
        return {"summary": "No code provided.", "safety_score": 0, "source": "none"}

    # Local static analysis
    analysis = analyze_code(code, language)
    base_score = analysis.get("safety_score", 50)
    base_summary = "\n".join(analysis.get("description_lines", [])) or "No detailed description available."

    result = {
        "summary": f"This {language.capitalize()} program appears to:\n{base_summary}",
        "safety_score": base_score,
        "source": "local_static"
    }

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.warning(" GEMINI_API_KEY not set — using local static summarizer only.")
        return result

    # Gemini REST API endpoint
    GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"

    payload = {
        "contents": [{
            "parts": [{
                "text": (
                    f"You are a secure code analysis assistant.\n"
                    f"Analyze this {language} code:\n```{language}\n{code}\n```\n"
                    "Respond in JSON format only with:\n"
                    "{'summary': 'brief description', 'safety_score': integer(1–100)}"
                )
            }]
        }]
    }

    try:
        response = requests.post(GEMINI_URL, json=payload, timeout=20)
        response.raise_for_status()
        data = response.json()

        # Extract Gemini response safely
        gemini_text = ""
        if (
            "candidates" in data and
            len(data["candidates"]) > 0 and
            "content" in data["candidates"][0] and
            "parts" in data["candidates"][0]["content"]
        ):
            gemini_text = data["candidates"][0]["content"]["parts"][0].get("text", "").strip()

        # Clean up possible ```json wrappers
        gemini_text = re.sub(r"```(json)?", "", gemini_text).strip()

        # Parse JSON or fallback
        try:
            parsed = json.loads(gemini_text)
            gemini_summary = parsed.get("summary", "").strip()
            gemini_score = int(parsed.get("safety_score", base_score))
        except Exception:
            logger.warning(" Gemini output not valid JSON — fallback to text.")
            gemini_summary = gemini_text
            gemini_score = base_score

        result = {
            "summary": gemini_summary or result["summary"],
            "safety_score": gemini_score,
            "source": "gemini_rest"
        }

    except Exception as e:
        logger.error(f" Gemini REST call failed: {e}")
        result["gemini_error"] = str(e)

    return result
