"""Run reproducible test scripts from the repository root, without real AI keys."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ["http_smoke", "service_smoke", "asr_timeout", "rewrite_latency", "eval_metrics"]
BROWSER = ["browser_smoke", "widget_smoke", "host_app_smoke", "identity_smoke",
           "region_smoke", "multimodal_mock", "rewrite_ui", "locale_smoke"]


def run(name, env):
    print(f"\n--- {name} ---", flush=True)
    subprocess.run([sys.executable, str(ROOT / "tests" / f"{name}.py")],
                   cwd=ROOT, env=env, check=True, timeout=180)


def browser_smoke(env):
    with tempfile.TemporaryDirectory() as tmp:
        env = {**env, "FEEDBACK_DB": str(Path(tmp) / "feedback.sqlite3"),
               "FEEDBACK_PORT": "18284", "FEEDBACK_DEMO_URL": "http://127.0.0.1:18284"}
        server = subprocess.Popen([sys.executable, "backend/server.py"], cwd=ROOT, env=env)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(env["FEEDBACK_DEMO_URL"] + "/", timeout=.5):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("Demo server exited")
                    time.sleep(.1)
            else:
                raise RuntimeError("Demo server not ready")
            run("browser_smoke", env)
        finally:
            server.terminate()
            server.wait(timeout=10)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--suite", choices=["all", "backend", "browser"], default="all")
    suite = args.parse_args().suite
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("FEEDBACK_", "REPORT_WHISPER_", "REPORT_ASR_"))}
    env.update(FEEDBACK_REPORT_AI="0", FEEDBACK_LOCAL_ASR="0",
               NO_PROXY="127.0.0.1,localhost")
    if suite in ("all", "backend"):
        for name in BACKEND:
            run(name, env)
    if suite in ("all", "browser"):
        for name in BROWSER:
            if name == "browser_smoke":
                browser_smoke(env)
            else:
                run(name, env)
    print("\nPASS: requested test suite", flush=True)


if __name__ == "__main__":
    main()
