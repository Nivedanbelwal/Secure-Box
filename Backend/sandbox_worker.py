# sandbox_worker.py
"""
Windows-friendly SandboxWorker

- Runs each submission in its own temporary directory.
- Uses CREATE_NEW_PROCESS_GROUP to isolate process group and enables robust killing.
- Enforces a wall timeout (default 30s).
- Truncates stdout/stderr to avoid huge outputs.
- Returns a consistent result schema.

Limitations:
- Windows does not support POSIX resource limits (RLIMIT). True memory/CPU capping
  requires job objects or running under a separate low-privilege user / container.
- This code reduces risk but is not a full replacement for containerization.
"""

import subprocess
import tempfile
import os
import logging
import time
import signal
import shutil
import uuid
from typing import Dict, Any

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Windows-specific creation flag to start a new process group
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)

# Output truncation limits (characters)
MAX_STDOUT_CHARS = 200_000
MAX_STDERR_CHARS = 200_000

class SandboxWorker:
    def __init__(self, timeout: int = 30):
        """
        timeout: wall time in seconds before we consider the submission TLE and force-kill.
        """
        self.timeout = timeout

    # ---------------- helper: truncate ----------------
    def _truncate(self, s: str, limit: int) -> str:
        if s is None:
            return ""
        if len(s) <= limit:
            return s
        return s[:limit] + "\n\n[output truncated]\n"

    # ---------------- helper: safe environment ----------------
    def _safe_environment(self) -> Dict[str, str]:
        """
        Minimal sanitized environment to prevent subprocess from 
        inheriting sensitive system variables or network access.
        """
        env = {
            "PATH": os.environ.get("PATH", ""),
            "LANG": "en_US.UTF-8",
            "PYTHONUNBUFFERED": "1",
            "NO_PROXY": "*",
            "HTTP_PROXY": "",
            "HTTPS_PROXY": "",
            "ALL_PROXY": "",
            "USER": "sandbox_user",
        }
        return env

    # ---------------- helper: kill process group (Windows friendly) ----------------
    def _kill_process_group(self, proc: subprocess.Popen):
        """
        Attempt to terminate the process and its children on Windows:
        1) send CTRL_BREAK_EVENT to the process group (works for console processes)
        2) fall back to proc.kill()
        3) last-resort: use taskkill to force-kill the tree
        """
        try:
            # try graceful console break
            proc.send_signal(signal.CTRL_BREAK_EVENT)
            time.sleep(0.2)
        except Exception:
            pass

        # try to kill the process
        try:
            proc.kill()
        except Exception:
            pass

        # final fallback: taskkill /PID <pid> /T /F
        try:
            # Only use taskkill if available
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except Exception:
            pass

    # ---------------- core runner used by language executors ----------------
    def _run_subprocess(self, cmd, cwd, input_text=""):
        """
        Launch subprocess on Windows in a new process group, capture output,
        enforce timeout, and robustly kill on timeout.
        Returns dict with stdout, stderr, returncode, elapsed, timed_out.
        """
        start = time.time()

        # Minimal sanitized environment: keep PATH so interpreters/compilers can be found,
        # drop everything else to avoid leaking host secrets.
        env = self._safe_environment()

        # Start process in new process group
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
                env=env,
                text=True,
                creationflags=CREATE_NEW_PROCESS_GROUP
            )

            # Prevent inherited file handles (basic sandboxing for Windows)
            if os.name == "nt":
                try:
                    proc.close_fds = True
                except Exception:
                    pass

        except FileNotFoundError as e:
            # Command not found (e.g., g++, node, python)
            return {
                "stdout": "",
                "stderr": str(e),
                "returncode": None,
                "elapsed": time.time() - start,
                "timed_out": False,
                "cmd_not_found": True
            }
        except Exception as e:
            return {
                "stdout": "",
                "stderr": f"Failed to launch process: {e}",
                "returncode": None,
                "elapsed": time.time() - start,
                "timed_out": False,
                "cmd_not_found": False
            }

        timed_out = False
        try:
            stdout, stderr = proc.communicate(input=input_text, timeout=self.timeout)
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            # Try to kill process group and collect output
            try:
                self._kill_process_group(proc)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                stdout, stderr = proc.communicate(timeout=2)
            except Exception:
                stdout, stderr = "", ""
            returncode = None

        elapsed = time.time() - start

        return {
            "stdout": stdout or "",
            "stderr": stderr or "",
            "returncode": returncode,
            "elapsed": elapsed,
            "timed_out": timed_out,
            "cmd_not_found": False
        }

    # ---------------- Python executor ----------------
    def _execute_python(self, code: str, stdin: str = '') -> Dict[str, Any]:
        """
        Keeps prompt-extraction UX: collects input("...") prompts and returns stdin_placeholder.
        Executes python in temp file under cwd=tmpdir to limit accidental relative writes.
        """
        import re

        start_time = time.time()
        pattern = r'input\((.*?)\)'
        prompts = re.findall(pattern, code)
        prompts = [p.strip().strip('"').strip("'") for p in prompts]
        code_to_run = re.sub(pattern, 'input()', code)

        tmpdir = tempfile.mkdtemp(prefix="sandbox_py_")
        script_path = os.path.join(tmpdir, "main.py")
        try:
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code_to_run)

            # Prefer python (system). Use 'python' - on Windows it's often python.exe
            runner = ["python", script_path]

            res = self._run_subprocess(runner, cwd=tmpdir, input_text=stdin)

            if res.get("cmd_not_found"):
                return {
                    "verdict": "SERVER_ERROR",
                    "error": "python interpreter not found on server",
                    "stdout": "",
                    "stderr": res.get("stderr", ""),
                    "execution_time": round((time.time() - start_time) * 1000, 2),
                    "success": False,
                    "stdin_placeholder": "\n".join(prompts)
                }

            if res["timed_out"]:
                return {
                    "verdict": "TLE",
                    "stdout": self._truncate(res["stdout"], MAX_STDOUT_CHARS),
                    "stderr": self._truncate(res["stderr"] or "Time Limit Exceeded", MAX_STDERR_CHARS),
                    "execution_time": self.timeout * 1000,
                    "success": False,
                    "stdin_placeholder": "\n".join(prompts)
                }

            verdict = "OK" if res["returncode"] == 0 else "RUNTIME_ERROR"
            return {
                "verdict": verdict,
                "stdout": self._truncate(res["stdout"], MAX_STDOUT_CHARS),
                "stderr": self._truncate(res["stderr"], MAX_STDERR_CHARS),
                "return_code": res["returncode"],
                "execution_time": round(res["elapsed"] * 1000, 2),
                "success": res["returncode"] == 0,
                "stdin_placeholder": "\n".join(prompts)
            }

        except Exception as e:
            return {
                "verdict": "RUNTIME_ERROR",
                "error": str(e),
                "stdout": "",
                "stderr": str(e),
                "execution_time": round((time.time() - start_time) * 1000, 2),
                "success": False,
                "stdin_placeholder": "\n".join(prompts)
            }
        finally:
            try:
                shutil.rmtree(tmpdir, ignore_errors=True)
            except Exception:
                pass

    # ---------------- C++ executor ----------------
    def _execute_cpp(self, code: str, stdin: str = '') -> Dict[str, Any]:
        """
        Write code to temp .cpp file, compile with g++ (must be available), run binary.
        Running binary occurs under tmpdir to avoid relative writes elsewhere.
        """
        start_time = time.time()
        tmpdir = tempfile.mkdtemp(prefix="sandbox_cpp_")
        src_path = os.path.join(tmpdir, "main.cpp")
        exe_path = os.path.join(tmpdir, "main.exe")  # Windows exe

        try:
            with open(src_path, "w", encoding="utf-8") as f:
                f.write(code)

            # Compile step
            compile_cmd = ["g++", "-O2", "-std=c++17", src_path, "-o", exe_path]
            compile_res = self._run_subprocess(compile_cmd, cwd=tmpdir, input_text="")

            if compile_res.get("cmd_not_found"):
                return {
                    "verdict": "SERVER_ERROR",
                    "error": "g++ not found on server",
                    "stdout": "",
                    "stderr": compile_res.get("stderr", ""),
                    "execution_time": round((time.time() - start_time) * 1000, 2),
                    "success": False
                }

            if compile_res["returncode"] != 0:
                return {
                    "verdict": "CE",
                    "stdout": self._truncate(compile_res.get("stdout", ""), MAX_STDOUT_CHARS),
                    "stderr": self._truncate(compile_res.get("stderr", ""), MAX_STDERR_CHARS),
                    "execution_time": round((time.time() - start_time) * 1000, 2),
                    "success": False
                }

            # Execute binary
            run_res = self._run_subprocess([exe_path], cwd=tmpdir, input_text=stdin)

            if run_res["timed_out"]:
                return {
                    "verdict": "TLE",
                    "stdout": self._truncate(run_res.get("stdout", ""), MAX_STDOUT_CHARS),
                    "stderr": self._truncate(run_res.get("stderr", "") or "Time Limit Exceeded", MAX_STDERR_CHARS),
                    "execution_time": self.timeout * 1000,
                    "success": False
                }

            verdict = "OK" if run_res["returncode"] == 0 else "RUNTIME_ERROR"
            return {
                "verdict": verdict,
                "stdout": self._truncate(run_res.get("stdout", ""), MAX_STDOUT_CHARS),
                "stderr": self._truncate(run_res.get("stderr", ""), MAX_STDERR_CHARS),
                "return_code": run_res.get("returncode"),
                "execution_time": round(run_res.get("elapsed", 0) * 1000, 2),
                "success": run_res.get("returncode") == 0
            }

        except Exception as e:
            return {
                "verdict": "RUNTIME_ERROR",
                "error": str(e),
                "stdout": "",
                "stderr": str(e),
                "execution_time": round((time.time() - start_time) * 1000, 2),
                "success": False
            }
        finally:
            try:
                shutil.rmtree(tmpdir, ignore_errors=True)
            except Exception:
                pass

    # ---------------- Java executor ----------------
    def _execute_java(self, code: str, stdin: str = '') -> Dict[str, Any]:
        """
        Writes code to Main.java, compiles with javac, runs with java.
        """
        import re
        start_time = time.time()
        tmpdir = tempfile.mkdtemp(prefix="sandbox_java_")
        # Try to detect class name; if none found, we still write Main.java
        match = re.search(r'public\s+class\s+(\w+)', code)
        class_name = match.group(1) if match else "Main"
        src_path = os.path.join(tmpdir, f"{class_name}.java")

        try:
            with open(src_path, "w", encoding="utf-8") as f:
                f.write(code)

            compile_cmd = ["javac", src_path]
            compile_res = self._run_subprocess(compile_cmd, cwd=tmpdir, input_text="")

            if compile_res.get("cmd_not_found"):
                return {
                    "verdict": "SERVER_ERROR",
                    "error": "javac not found on server",
                    "stdout": "",
                    "stderr": compile_res.get("stderr", ""),
                    "execution_time": round((time.time() - start_time) * 1000, 2),
                    "success": False
                }

            if compile_res["returncode"] != 0:
                return {
                    "verdict": "CE",
                    "stdout": self._truncate(compile_res.get("stdout", ""), MAX_STDOUT_CHARS),
                    "stderr": self._truncate(compile_res.get("stderr", ""), MAX_STDERR_CHARS),
                    "execution_time": round((time.time() - start_time) * 1000, 2),
                    "success": False
                }

            # Run class
            run_cmd = ["java", "-cp", tmpdir, class_name]
            run_res = self._run_subprocess(run_cmd, cwd=tmpdir, input_text=stdin)

            if run_res["timed_out"]:
                return {
                    "verdict": "TLE",
                    "stdout": self._truncate(run_res.get("stdout", ""), MAX_STDOUT_CHARS),
                    "stderr": self._truncate(run_res.get("stderr", "") or "Time Limit Exceeded", MAX_STDERR_CHARS),
                    "execution_time": self.timeout * 1000,
                    "success": False
                }

            verdict = "OK" if run_res["returncode"] == 0 else "RUNTIME_ERROR"
            return {
                "verdict": verdict,
                "stdout": self._truncate(run_res.get("stdout", ""), MAX_STDOUT_CHARS),
                "stderr": self._truncate(run_res.get("stderr", ""), MAX_STDERR_CHARS),
                "return_code": run_res.get("returncode"),
                "execution_time": round(run_res.get("elapsed", 0) * 1000, 2),
                "success": run_res.get("returncode") == 0
            }

        except Exception as e:
            return {
                "verdict": "RUNTIME_ERROR",
                "error": str(e),
                "stdout": "",
                "stderr": str(e),
                "execution_time": round((time.time() - start_time) * 1000, 2),
                "success": False
            }
        finally:
            try:
                shutil.rmtree(tmpdir, ignore_errors=True)
            except Exception:
                pass

    # ---------------- JavaScript executor ----------------
    def _execute_javascript(self, code: str, stdin: str = '') -> Dict[str, Any]:
        start_time = time.time()
        tmpdir = tempfile.mkdtemp(prefix="sandbox_js_")
        script_path = os.path.join(tmpdir, "main.js")

        try:
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)

            run_res = self._run_subprocess(["node", script_path], cwd=tmpdir, input_text=stdin)

            if run_res.get("cmd_not_found"):
                return {
                    "verdict": "SERVER_ERROR",
                    "error": "node (Node.js) not found on server",
                    "stdout": "",
                    "stderr": run_res.get("stderr", ""),
                    "execution_time": round((time.time() - start_time) * 1000, 2),
                    "success": False
                }

            if run_res["timed_out"]:
                return {
                    "verdict": "TLE",
                    "stdout": self._truncate(run_res.get("stdout", ""), MAX_STDOUT_CHARS),
                    "stderr": self._truncate(run_res.get("stderr", "") or "Time Limit Exceeded", MAX_STDERR_CHARS),
                    "execution_time": self.timeout * 1000,
                    "success": False
                }

            verdict = "OK" if run_res["returncode"] == 0 else "RUNTIME_ERROR"
            return {
                "verdict": verdict,
                "stdout": self._truncate(run_res.get("stdout", ""), MAX_STDOUT_CHARS),
                "stderr": self._truncate(run_res.get("stderr", ""), MAX_STDERR_CHARS),
                "return_code": run_res.get("returncode"),
                "execution_time": round(run_res.get("elapsed", 0) * 1000, 2),
                "success": run_res.get("returncode") == 0
            }
        except Exception as e:
            return {
                "verdict": "RUNTIME_ERROR",
                "error": str(e),
                "stdout": "",
                "stderr": str(e),
                "execution_time": round((time.time() - start_time) * 1000, 2),
                "success": False
            }
        finally:
            try:
                shutil.rmtree(tmpdir, ignore_errors=True)
            except Exception:
                pass

    # ---------------- Public API ----------------
    def execute_code(self, code: str, language: str = 'python', stdin: str = '') -> Dict[str, Any]:
        """
        Public method - dispatches to language-specific executors.
        """
        lang = language.lower()
        if lang == 'python':
            return self._execute_python(code, stdin)
        if lang in ('cpp', 'c++'):
            return self._execute_cpp(code, stdin)
        if lang == 'java':
            return self._execute_java(code, stdin)
        if lang in ('javascript', 'js'):
            return self._execute_javascript(code, stdin)
        return {
            "verdict": "UNSUPPORTED_LANGUAGE",
            "error": f"Unsupported language: {language}",
            "stdout": "",
            "stderr": "",
            "execution_time": 0,
            "success": False
        }


# ---------------- Test harness ----------------
if __name__ == "__main__":
    w = SandboxWorker(timeout=10)
    # Quick python test
    print("Python test:", w.execute_code("print('hello from sandbox')", "python"))
    # Quick infinite loop test (should TLE)
    print("Infinite loop test (TLE):", w.execute_code("while True:\n    pass\n", "python"))
