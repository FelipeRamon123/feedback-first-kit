"""Opt-in live benchmarks; no personal content, no paid-model fallback."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "evals"
sys.path.insert(0, str(ROOT / "backend"))


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold())


def wer(reference, actual):
    """Word error rate: edit distance divided by reference word count."""
    a, b = words(reference), words(actual)
    if not a:
        raise ValueError("Reference must contain words")
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        next_row = [i]
        for j, y in enumerate(b, 1):
            next_row.append(min(row[j] + 1, next_row[j-1] + 1, row[j-1] + (x != y)))
        row = next_row
    return row[-1] / len(a)


def speech_file(case, tmp):
    if "file" in case:
        return FIX / case["file"]
    # Generate a reproducible synthetic-language sample, never a user's recording.
    wav = tmp / (case["id"] + ".wav")
    ogg = tmp / (case["id"] + ".ogg")
    subprocess.run(["espeak-ng", "-v", case["voice"], "-s", "145", "-w", str(wav),
                    case["reference"]], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-ar", "16000",
                    "-ac", "1", "-c:a", "libopus", "-b:a", "24k", str(ogg)], check=True)
    return ogg


def seconds(path):
    result = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)], text=True)
    return float(result.strip())


SIDECAR_REQUEST = """import json,sys,urllib.request
req=urllib.request.Request('http://127.0.0.1:8079/transcribe',sys.stdin.buffer.read(),
                           headers={'Content-Type':'audio/ogg'})
with urllib.request.urlopen(req,timeout=240) as r:
 print(r.read().decode())
"""


def asr(compose):
    cases = json.loads((FIX / "speech.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as directory:
        for case in cases:
            path = speech_file(case, Path(directory))
            duration = seconds(path)
            started = time.monotonic()
            if compose:
                raw = subprocess.check_output(["docker", "compose", "exec", "-T", "report-asr",
                    "python", "-c", SIDECAR_REQUEST], cwd=ROOT, input=path.read_bytes(), timeout=260)
            else:
                req = urllib.request.Request("http://127.0.0.1:8079/transcribe",
                    path.read_bytes(), headers={"Content-Type": "audio/ogg"})
                with urllib.request.urlopen(req, timeout=240) as response:
                    raw = response.read()
            elapsed = time.monotonic() - started
            result = json.loads(raw)
            if result.get("ok") is not True or not words(result.get("text", "")):
                raise RuntimeError(f"No usable transcript for {case['id']}")
            actual = result["text"]
            print(json.dumps({"case": case["id"], "language": case["language"],
                "audio_seconds": round(duration, 2), "elapsed_seconds": round(elapsed, 2),
                "real_time_factor": round(elapsed / duration, 3),
                "wer": round(wer(case["reference"], actual), 3),
                "reference": case["reference"], "transcript": actual,
                "source": case["source"]}, ensure_ascii=False), flush=True)


def rewrite():
    from report_ai import OpenRouterReports
    adapter = OpenRouterReports()
    if not adapter.rewrite:
        raise SystemExit("Set FEEDBACK_REPORT_AI=1 and a valid private key; only free routes are accepted.")
    for case in json.loads((FIX / "rewrite.json").read_text(encoding="utf-8")):
        started = time.monotonic()
        value = adapter.organize(case["input"])
        if not value or not value.strip():
            raise RuntimeError(f"No rewrite for {case['id']}")
        lowered = value.casefold()
        print(json.dumps({"case": case["id"], "elapsed_seconds": round(time.monotonic()-started, 2),
             "input": case["input"], "rewrite": value, "human_review": case["checks"],
             "missing_terms": [s for s in case["required"] if s not in lowered],
             "unexpected_terms": [s for s in case["forbidden"] if s in lowered]},
             ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--asr-compose", action="store_true")
    mode.add_argument("--asr-local", action="store_true")
    mode.add_argument("--rewrite", action="store_true")
    args = parser.parse_args()
    if args.rewrite:
        rewrite()
    else:
        asr(args.asr_compose)
