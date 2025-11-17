# static_analyzer.py
"""
Simple rule-based static analyzer for code safety.
Checks for dangerous keywords and assigns a safety score.
"""

import re

DANGEROUS_PATTERNS = {
    "system_calls": [r"os\.system", r"subprocess", r"eval", r"exec"],
    "network_access": [r"requests", r"socket", r"urllib", r"http"],
    "file_access": [r"open\s*\(", r"os\.remove", r"os\.rmdir", r"shutil"],
}

def analyze_code(code: str, language: str):
    score = 100
    description_lines = []

    # Check for each pattern
    for category, patterns in DANGEROUS_PATTERNS.items():
        found = []
        for pat in patterns:
            if re.search(pat, code):
                found.append(pat)
                score -= 15
        if found:
            description_lines.append(f"- Uses potentially unsafe {category.replace('_', ' ')} functions: {', '.join(found)}")

    if score >= 90:
        description_lines.append("- No obvious unsafe operations detected.")
    elif score >= 70:
        description_lines.append("- Some possibly unsafe code detected, review recommended.")
    else:
        description_lines.append("- High risk: code contains dangerous operations.")

    score = max(0, min(100, score))

    return {
        "description_lines": description_lines,
        "safety_score": score
    }
