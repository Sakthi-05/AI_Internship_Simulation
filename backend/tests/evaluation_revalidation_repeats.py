"""Bounded live repeatability of historical development cases; never a holdout."""
import argparse
import asyncio
import hashlib
import json
import statistics
import time
from pathlib import Path
from unittest.mock import patch

import httpx

import phase8_benchmark as pilot
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.internship_evaluator import EvaluationFailure, _SYSTEM, evaluate


async def run(output, cap):
    if output.exists():
        raise SystemExit("Refusing to overwrite a prior experiment")
    records, requests = [], []
    current, stopped = None, None
    original = httpx.AsyncClient.post

    def save():
        output.write_text(json.dumps({"protocol": "historical development cases, provisional reference labels; not holdout",
                                      "prompt_sha256": hashlib.sha256(_SYSTEM.encode()).hexdigest(),
                                      "requests": requests, "observations": records}, indent=2) + "\n", encoding="utf-8")

    async def counted(client, url, *args, **kwargs):
        nonlocal stopped
        if "generativelanguage.googleapis.com" not in str(url):
            return await original(client, url, *args, **kwargs)
        if len(requests) >= cap or stopped:
            raise GeminiAuthenticationError("Experiment request boundary")
        entry = {"case": current[0], "repeat": current[1], "model": str(url).split('/models/')[-1].split(':')[0]}
        requests.append(entry)
        started = time.perf_counter()
        try:
            response = await original(client, url, *args, **kwargs)
            entry["http_status"] = response.status_code
            if response.is_success:
                usage = response.json().get("usageMetadata") or {}
                entry["tokens"] = {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount")}
            if response.status_code in (401, 403, 429) or (response.status_code == 503 and len(requests) > 1
                    and requests[-2].get("http_status") == 503):
                stopped = response.status_code
            return response
        finally:
            entry["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
            save()

    with patch.object(httpx.AsyncClient, "post", counted):
        for case in pilot.CASES:
            for repeat in range(1, 4):
                current = (case[0], repeat)
                task, context, reference = pilot.contract(case)
                row = {"case": case[0], "role": case[1], "repeat": repeat, "reference": reference}
                if len(requests) >= cap or stopped:
                    row["failure"] = "not_run_after_transport_stop"
                else:
                    try:
                        result, outcome, model = await evaluate(task, context)
                        row["result"] = {"outcome": outcome, "score": result.score, "model": model,
                                         "criteria": {item.criterion_id: item.status for item in result.findings},
                                         "artifacts": [item.model_dump(mode="json") for item in result.artifacts]}
                    except EvaluationFailure as exc:
                        row["failure"] = (f"provider_stop_{stopped}" if stopped else
                                          "transport_cap" if len(requests) >= cap else exc.code)
                records.append(row)
                save()
    summaries = {}
    for case in pilot.CASES:
        rows = [r for r in records if r["case"] == case[0] and "result" in r]
        scores = [r["result"]["score"] for r in rows if r["result"]["score"] is not None]
        summaries[case[0]] = {"completed": len(rows), "outcomes": [r["result"]["outcome"] for r in rows],
                              "scores": scores, "mean": statistics.mean(scores) if scores else None,
                              "sample_sd": statistics.stdev(scores) if len(scores) > 1 else None,
                              "range": [min(scores), max(scores)] if scores else None,
                              "criterion_patterns": [r["result"]["criteria"] for r in rows]}
    print(json.dumps({"actual_requests": len(requests), "provider_stop": stopped, "summaries": summaries}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--cap", type=int, required=True, choices=range(1, 25))
    args = parser.parse_args()
    asyncio.run(run(args.output, args.cap))
