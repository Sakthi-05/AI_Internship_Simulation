"""Run a separately graded frozen partition after human references are locked."""
import argparse
import asyncio
import hashlib
import json
import time
from pathlib import Path
from unittest.mock import patch

import httpx

from evaluation_revalidation_grade import score
from phase8_benchmark import contract
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.internship_evaluator import EvaluationFailure, _SYSTEM, evaluate


async def run(graded_path, partition, output, cap):
    graded = json.loads(graded_path.read_text(encoding="utf-8"))
    status = score(graded, [])[partition]
    if status["status"] != "compared":
        raise ValueError("Independent human reference judgments must be completed before live evaluation")
    if output.exists():
        raise ValueError("Refusing to overwrite existing experiment")
    cases = [case for case in graded["cases"] if case["partition"] == partition]
    requests, predictions = [], []
    active, stop = None, None
    original = httpx.AsyncClient.post

    def save():
        output.write_text(json.dumps({"partition": partition, "protocol": "frozen human-reviewed cases",
                                      "prompt_sha256": hashlib.sha256(_SYSTEM.encode()).hexdigest(),
                                      "requests": requests, "predictions": predictions}, indent=2) + "\n", encoding="utf-8")

    async def counted(client, url, *args, **kwargs):
        nonlocal stop
        if "generativelanguage.googleapis.com" not in str(url):
            return await original(client, url, *args, **kwargs)
        if stop or len(requests) >= cap:
            raise GeminiAuthenticationError("Experiment transport boundary")
        row = {"case_id": active, "model": str(url).split("/models/")[-1].split(":")[0]}
        requests.append(row)
        started = time.perf_counter()
        try:
            response = await original(client, url, *args, **kwargs)
            row["http_status"] = response.status_code
            if response.is_success:
                usage = response.json().get("usageMetadata") or {}
                row["tokens"] = {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount")}
            if response.status_code in (401, 403, 429) or (response.status_code == 503 and len(requests) > 1
                    and requests[-2].get("http_status") == 503):
                stop = response.status_code
            return response
        finally:
            row["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
            save()

    with patch.object(httpx.AsyncClient, "post", counted):
        for item in cases:
            active = item["case_id"]
            specification = item["specification"]
            criteria = specification["criteria"]
            source = (active, item["role"], item["difficulty"], item["format"], specification["title"],
                      criteria[0]["description"], criteria[1]["description"], item["evidence"], (), None, "UNRELATED")
            task, context, _ = contract(source)
            task = task.model_copy(update={"workplace_context": specification["context"],
                                           "deliverable": specification["deliverable"],
                                           "constraints": specification["constraints"]})
            context["task"] = task.model_dump(mode="json")
            context["project_context"] = specification["context"]
            if item.get("previous_evidence") is not None:
                previous = item["previous_evidence"]
                context["previous"] = {"changed_files_before": previous,
                    "added_or_modified_paths": sorted(key for key, value in item["evidence"].items() if previous.get(key) != value),
                    "feedback": []}
            row = {"case_id": active}
            if stop or len(requests) >= cap:
                row["failure"] = "not_run_after_transport_stop"
            else:
                try:
                    result, outcome, model = await evaluate(task, context)
                    row["result"] = {"outcome": outcome, "score": result.score, "model": model,
                                     "criteria": {"required" if f.criterion_id == "mandatory" else "extension": f.status
                                                  for f in result.findings},
                                     "findings": [f.model_dump(mode="json") for f in result.findings],
                                     "feedback": result.feedback}
                except EvaluationFailure as exc:
                    row["failure"] = f"provider_stop_{stop}" if stop else "transport_cap" if len(requests) >= cap else exc.code
            predictions.append(row)
            save()
    print(f"{len(requests)} actual requests; {sum('result' in r for r in predictions)} validated cases")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("graded", type=Path)
    parser.add_argument("partition", choices=["calibration", "held_out_unreviewed"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--cap", type=int, required=True, choices=range(1, 81))
    args = parser.parse_args()
    asyncio.run(run(args.graded, args.partition, args.output, args.cap))
