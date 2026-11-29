"""At most two native evidence-compatibility closure probes. No database writes."""
import argparse
import asyncio
import json
from pathlib import Path
import time
from unittest.mock import patch

import httpx

from app.services.internship_evaluator import EvaluationFailure, evaluate
from phase8_benchmark import contract
from phase82_benchmark import grading_package


async def probe(output, case_filter=None):
    # Separate from the blinded package. These predictions are provisional.
    selected = {"HG-FE-03": ("unmet", "unmet", "CHANGES_REQUESTED"),
                "HG-DA-03": ("unmet", "unmet", "CHANGES_REQUESTED")}
    rows, transport = [], []
    case_id, stop = None, False
    original = httpx.AsyncClient.post

    def save():
        output.write_text(json.dumps({"observations": rows, "requests": transport}, indent=2), encoding="utf-8")

    async def counted(client, url, *args, **kwargs):
        nonlocal stop
        if "generativelanguage.googleapis.com" not in str(url):
            return await original(client, url, *args, **kwargs)
        if stop or any(row["case_id"] == case_id for row in transport):
            if transport:
                transport[-1]["retry_blocked_by_budget"] = True
            raise EvaluationFailure("closure_retry_budget_exhausted", "Closure transport budget reached")
        item = {"case_id": case_id, "model": str(url).split("/models/")[-1].split(":")[0]}
        transport.append(item)
        begin = time.perf_counter()
        try:
            response = await original(client, url, *args, **kwargs)
            item["http_status"] = response.status_code
            stop = response.status_code in {401, 403, 429, 503}
            if response.is_success:
                usage = response.json().get("usageMetadata") or {}
                item["tokens"] = {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount")}
            return response
        finally:
            item["latency_ms"] = round(1000 * (time.perf_counter() - begin), 1)
            save()

    package = {case["case_id"]: case for case in grading_package()["cases"]}
    with patch.object(httpx.AsyncClient, "post", counted):
        for case_id, expected in selected.items():
            if case_filter and case_id != case_filter:
                continue
            if stop:
                break
            case = package[case_id]
            spec = case["specification"]
            task, context, _ = contract((case_id, case["role"], case["difficulty"], case["format"], spec["title"],
                                         spec["criteria"][0]["description"], spec["criteria"][1]["description"],
                                         case["evidence"], expected[:2], None, expected[-1]))
            row = {"case_id": case_id, "reference": {"status": "provisional", "criteria": dict(
                zip(("mandatory", "improvement"), expected[:2])), "outcome": expected[-1]}}
            try:
                evaluation, outcome, _ = await evaluate(task, context)
                row["result"] = {"score": evaluation.score, "outcome": outcome,
                                 "criteria": {item.criterion_id: item.status for item in evaluation.findings},
                                 "findings": [item.model_dump(mode="json") for item in evaluation.findings],
                                 "feedback": evaluation.feedback}
            except EvaluationFailure as exc:
                row["failure"] = exc.code
                last = transport[-1] if transport else {}
                if last.get("retry_blocked_by_budget"):
                    row["diagnostic"] = "provider_overload" if last.get("http_status") == 503 else "retry_not_run"
            rows.append(row)
            save()
    print(f"{len(transport)} actual requests: {[(row['case_id'], row.get('result', {}).get('outcome'), row.get('failure')) for row in rows]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", choices=("HG-FE-03", "HG-DA-03"))
    args = parser.parse_args()
    asyncio.run(probe(args.output, args.case))
