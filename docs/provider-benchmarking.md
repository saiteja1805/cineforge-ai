# Live provider benchmark

The benchmark runner compares text providers using the same project fixture. It runs screenplay generation and then Director shot planning for each candidate. Director is marked passed only if the existing Pydantic parsing and continuity validator both succeed.

## Run

From the repository root, activate the project virtual environment and ensure the backend dependencies are installed.

```powershell
$env:PYTHONPATH = "backend"
python -m backend.scripts.benchmark_providers --input backend/fixtures/benchmark_project.json --candidate gemini:gemini-3.8-flash --candidate groq:openai/gpt-oss-120b --output benchmark-results.json
```

Configure the matching API keys first (for example, `GEMINI_API_KEY` and `GROQ_API_KEY`). Candidate syntax is `provider:model`; repeat `--candidate` to add models. Supported providers are those registered in `ai_providers/registry.py`.

The runner writes a JSON report and does not write to the application database. Each candidate is run sequentially, and both task provider/model settings are temporarily set to that candidate.

## How to interpret results

- **Screenplay passed** means the response parsed into the Pydantic screenplay schema and met the existing scene-count and duration checks.
- **Director passed** means the Director response parsed and passed the existing continuity validator.
- **Latency** includes the existing retry/repair behavior.
- Token usage and cost are not included yet because the current generation service boundary does not expose usage metadata.
- Human review is still required for story quality, character consistency, cinematic quality and whether the shot plan is actually production-ready.

Use the same fixture and model parameters for fair comparisons. Do not compare results from different prompt or validator revisions as if they were equivalent.
