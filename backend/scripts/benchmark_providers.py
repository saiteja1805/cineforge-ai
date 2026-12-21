"""Run repeatable live-provider benchmarks against a CineForge project fixture.

Usage (from repository root):
  python -m backend.scripts.benchmark_providers --input backend/fixtures/benchmark_project.json --candidate gemini:gemini-3.8-flash --candidate groq:openai/gpt-oss-120b

Provider API keys are read from the normal {PROVIDER}_API_KEY environment variables.
This script never writes to the application database.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


def parse_candidate(value: str) -> tuple[str, str]:
    provider, separator, model = value.partition(":")
    if not separator or not provider.strip() or not model.strip():
        raise argparse.ArgumentTypeError("Candidates must use provider:model format.")
    return provider.strip().lower(), model.strip()


def benchmark_candidate(provider: str, model: str, project: dict) -> dict:
    os.environ["SCREENPLAY_PROVIDER"] = provider
    os.environ["SCREENPLAY_MODEL"] = model
    os.environ["DIRECTOR_PROVIDER"] = provider
    os.environ["DIRECTOR_MODEL"] = model

    result = {
        "provider": provider,
        "model": model,
        "screenplay": {"status": "not_run"},
        "director": {"status": "not_run"},
    }

    from app.integrations.gemini_provider import generate_screenplay
    from app.integrations.director_provider import generate_director_plan

    screenplay = None
    started = time.perf_counter()
    try:
        screenplay_model = generate_screenplay(project)
        elapsed = time.perf_counter() - started
        screenplay = screenplay_model.model_dump(mode="json")
        result["screenplay"] = {
            "status": "passed",
            "latency_seconds": round(elapsed, 3),
            "scene_count": len(screenplay["scenes"]),
            "requested_duration_seconds": project["duration_seconds"],
            "generated_duration_seconds": sum(
                scene["duration_seconds"] for scene in screenplay["scenes"]
            ),
        }
    except Exception as exc:
        result["screenplay"] = {
            "status": "failed",
            "latency_seconds": round(time.perf_counter() - started, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }
        return result

    started = time.perf_counter()
    try:
        plan = generate_director_plan(project, screenplay)
        result["director"] = {
            "status": "passed",
            "latency_seconds": round(time.perf_counter() - started, 3),
            "shot_count": len(plan.get("shots", [])),
            "continuity_validation": "passed",
        }
    except Exception as exc:
        result["director"] = {
            "status": "failed",
            "latency_seconds": round(time.perf_counter() - started, 3),
            "error": f"{type(exc).__name__}: {exc}",
            "continuity_validation": "not_passed",
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON file containing a project object.")
    parser.add_argument(
        "--candidate",
        action="append",
        type=parse_candidate,
        required=True,
        help="Provider/model pair; repeat to compare candidates (example: groq:openai/gpt-oss-120b).",
    )
    parser.add_argument("--output", default="provider_benchmark_results.json")
    args = parser.parse_args()

    project = json.loads(Path(args.input).read_text(encoding="utf-8"))
    required = {"title", "story_idea", "duration_seconds", "aspect_ratio", "animation_style"}
    missing = sorted(required - set(project))
    if missing:
        parser.error("Project fixture is missing required fields: " + ", ".join(missing))

    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "project_title": project["title"],
        "results": [
            benchmark_candidate(provider, model, project)
            for provider, model in args.candidate
        ],
        "notes": [
            "Runs screenplay and Director generation sequentially for each candidate.",
            "Director status is passed only when the existing Pydantic and continuity validation succeeds.",
            "Token usage and cost are not reported yet because usage metadata is not propagated through the service-level generation APIs.",
            "Creative quality still requires human review; latency and validation are not a quality score.",
        ],
    }
    output_path = Path(args.output)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Saved benchmark report to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
