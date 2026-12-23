# Contributing

Please keep changes focused and use synthetic data in tests. Never commit API keys, real reports, private URLs or personal recordings.

## Run the tests

Use Python 3.12, Node.js (for the independent gateway test), OpenSSL and Chromium.

```sh
python -m venv .venv
# Activate the virtual environment for your OS.
pip install -r requirements-dev.txt
python -m playwright install chromium
python tests/run.py
```

On Linux, Playwright may also require `python -m playwright install --with-deps chromium`. Run only the backend or browser suite with `--suite backend` or `--suite browser`. The tests use temporary databases and controlled model responses, without provider credentials. GitHub Actions runs them on pushes and pull requests, and builds the Docker services separately.

- `examples/`: interactive demonstrations intended for users.
- `tests/fixtures/`: reusable synthetic host and evaluation inputs.
- `tests/*smoke.py`: integration and regression checks, against real product code.
- `tests/multimodal_mock.py`, `tests/rewrite_latency.py`: controlled dependencies for errors, retries and the assistance flow; assertions are in the tests.

## Optional live model evaluations

From the repository root, with the voice profile running, install FFmpeg and eSpeak NG, then run:

```sh
python tests/evals.py --asr-compose
```

The script records end-to-end time, real-time factor and word error rate against known synthetic English and Portuguese speech. The English recording is checked in; the Portuguese sample is generated from the reference text using eSpeak NG. To compare repeat runs, keep the generator/model version and machine fixed. Synthetic clips are not a representative accuracy dataset; no arbitrary latency or accuracy threshold is enforced as a release gate. See [speech evaluation limits](docs/VALIDATION.md#speech-evaluation-limits) for the known Portuguese synthetic-speech case. When investigating it, compare automatic language detection with a fixed language using the same input.

To compare real rewrites, set `FEEDBACK_REPORT_AI=1` and provide a private `FEEDBACK_OPENROUTER_KEY` in your shell, then explicitly run `python tests/evals.py --rewrite`. The existing adapter restricts requests to free routes. Review the emitted text against the per-case checklist; automated term checks are hints rather than a quality score. Live OpenRouter evaluation is never executed in CI.

Please include the tests relevant to your change in a pull request.
