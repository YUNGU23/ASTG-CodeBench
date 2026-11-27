"""Resumable live multimodal API benchmark runner using .env (supports dual Gemini keys + 2nd provider).

Features:
- Loads keys strictly from local .env (never logs or prints secrets)
- Supports 2 Google AI Studio keys (GEMINI_API_KEY_1 & GEMINI_API_KEY_2) with round-robin + 429 backoff
- Checkpoints every single response to immutable JSONL under runs/ and auto-resumes if interrupted
- ZERO synthetic fallback: refuses to run if credentials are missing
- Outputs unified Table 1 (Markdown + JSON) with paired Exact McNemar (Holm-Bonferroni) vs ASTG Verifier
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path
from urllib import error, request

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from dotenv import load_dotenv

from astg_codebench.baselines.llm_evaluator import (
    CasePrediction,
    EvaluationSummary,
    exact_mcnemar_pvalue,
    format_markdown_table,
    holm_bonferroni,
    run_deterministic_baselines,
    score_predictions,
)
from astg_codebench.baselines.prompt_templates import (
    SYSTEM_PROMPT,
    build_json_user_prompt,
    build_png_user_prompt,
)
from astg_codebench.evaluate import load_suite
from astg_codebench.schemas.layout import GroundTruthRecord, LayoutTestCase, Verdict

DATA_ROOT = BASE_DIR / "data" / "v1.0"
RUNS_DIR = BASE_DIR / "runs"


def _load_existing_jsonl(path: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        done[rec["case_id"]] = rec
    return done


def _parse_verdict(content: str) -> tuple[Verdict, dict]:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
    except Exception:
        parsed = {"raw_text": content[:400], "verdict": "INDETERMINATE"}
    raw_v = str(parsed.get("verdict", "INDETERMINATE")).upper().strip()
    verdict = Verdict(raw_v) if raw_v in ("PASS", "FAIL", "INDETERMINATE") else Verdict.INDETERMINATE
    return verdict, parsed


def _call_chat_completion(
    base_url: str,
    api_key: str,
    model: str,
    user_content: object,
    timeout_sec: int = 90,
    use_json_mode: bool = True,
    extra_body: dict | None = None,
) -> tuple[dict, float]:
    payload: dict = {
        "model": model,
        "temperature": 0.0,
        "max_tokens": 512,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }
    if use_json_mode:
        payload["response_format"] = {"type": "json_object"}
    if extra_body:
        payload.update(extra_body)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    if "openrouter.ai" in base_url:
        headers["HTTP-Referer"] = "https://github.com/YUNGU23/ASTG-CodeBench"
        headers["X-Title"] = "ASTG-CodeBench"
    req = request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    t0 = time.perf_counter()
    try:
        with request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data, (time.perf_counter() - t0) * 1000.0
    except error.HTTPError as e:
        if e.code == 400 and use_json_mode:
            body = e.read().decode("utf-8", errors="ignore")
            if "response_format" in body.lower() or "json" in body.lower():
                return _call_chat_completion(
                    base_url, api_key, model, user_content, timeout_sec,
                    use_json_mode=False, extra_body=extra_body,
                )
            raise error.HTTPError(e.url, e.code, body, e.headers, None) from None
        raise


def run_provider_modality(
    label: str,
    base_url: str,
    api_keys: list[str],
    model: str,
    modality: str,
    cases: list[LayoutTestCase],
    truths: list[GroundTruthRecord],
    log_path: Path,
    delay_sec: float,
    extra_body: dict | None = None,
) -> EvaluationSummary:
    if not api_keys:
        raise RuntimeError(f"[{label}] No API key found in .env — refusing synthetic fallback.")
    truth_map = {g.case_id: g for g in truths}
    existing = _load_existing_jsonl(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    png_dir = DATA_ROOT / "renders"

    key_idx = 0
    with log_path.open("a", encoding="utf-8") as lf:
        for i, c in enumerate(cases, start=1):
            if c.case_id in existing:
                continue

            if modality == "json":
                user_content: object = build_json_user_prompt(c)
            else:
                img_path = png_dir / f"{c.case_id}.png"
                if not img_path.exists():
                    raise FileNotFoundError(f"Missing PNG render {img_path}; run `generate --render-pngs` first.")
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                user_content = [
                    {"type": "text", "text": build_png_user_prompt(c)},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"}},
                ]

            last_err: Exception | None = None
            raw_resp = None
            dt_ms = 0.0
            for attempt in range(max(4, len(api_keys) * 3)):
                active_key = api_keys[key_idx % len(api_keys)]
                key_idx += 1
                try:
                    raw_resp, dt_ms = _call_chat_completion(
                        base_url, active_key, model, user_content, extra_body=extra_body
                    )
                    break
                except error.HTTPError as e:
                    last_err = e
                    body = e.read().decode("utf-8", errors="ignore")[:240]
                    if e.code in (429, 500, 502, 503, 504):
                        wait = min(45.0, 4.0 * (attempt + 1))
                        print(f"  [retry {attempt+1}] {label}/{modality} HTTP {e.code} on {c.case_id}; sleeping {wait:.1f}s...", flush=True)
                        time.sleep(wait)
                        continue
                    raise RuntimeError(f"[{label}] HTTP {e.code}: {body}") from e
                except Exception as e:
                    last_err = e
                    wait = min(20.0, 3.0 * (attempt + 1))
                    print(f"  [retry {attempt+1}] {label}/{modality} error on {c.case_id}: {e}; sleeping {wait:.1f}s...", flush=True)
                    time.sleep(wait)

            if raw_resp is None:
                raise RuntimeError(f"[{label}] Failed on {c.case_id} after retries: {last_err}")

            msg = raw_resp["choices"][0]["message"]
            content = msg.get("content") or msg.get("reasoning_content") or ""
            verdict, parsed = _parse_verdict(content)
            rec = {
                "case_id": c.case_id,
                "model": model,
                "modality": modality,
                "verdict": verdict.value,
                "latency_ms": round(dt_ms, 2),
                "parsed": parsed,
                "usage": raw_resp.get("usage", {}),
            }
            lf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            lf.flush()
            existing[c.case_id] = rec
            print(f"  [{i:3d}/{len(cases)}] {label} ({modality.upper()}) {c.case_id[:13]} -> {verdict.value} ({dt_ms:.0f} ms)", flush=True)
            if delay_sec > 0:
                time.sleep(delay_sec)

    preds = [
        CasePrediction(
            case_id=c.case_id,
            pair_id=truth_map[c.case_id].pair_id,
            predicted=Verdict(existing[c.case_id]["verdict"]),
            expected=truth_map[c.case_id].expected_verdict,
            latency_ms=float(existing[c.case_id]["latency_ms"]),
            model_name=f"{model} ({modality})",
        )
        for c in cases
    ]
    return score_predictions(f"{model} [{modality.upper()}]", "Live Multimodal API", preds, truth_map)


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    parser = argparse.ArgumentParser(description="Run resumable ASTG-CodeBench live API evaluation from .env.")
    parser.add_argument("--provider", choices=["gemini", "nvidia", "other", "all"], default="all")
    parser.add_argument("--modality", choices=["json", "png", "both"], default="both")
    parser.add_argument("--limit", type=int, default=0, help="Pilot limit (e.g., 12); 0 = full N=140.")
    parser.add_argument("--delay", type=float, default=None, help="Override REQUEST_DELAY_SEC.")
    args = parser.parse_args()

    cases, truths = load_suite(DATA_ROOT)
    if args.limit > 0:
        chosen_idx = [0, 1, 20, 21, 40, 41, 60, 61, 80, 81, 120, 130][: args.limit]
        cases = [cases[i] for i in chosen_idx]
        truths = [truths[i] for i in chosen_idx]

    delay = args.delay if args.delay is not None else float(os.getenv("REQUEST_DELAY_SEC", "3.5"))
    tag = f"pilot{len(cases)}" if args.limit > 0 else "full140"
    modalities = ["json", "png"] if args.modality == "both" else [args.modality]

    summaries = run_deterministic_baselines(cases, truths)

    if args.provider in ("gemini", "all"):
        g_keys = [k.strip() for k in (os.getenv("GEMINI_API_KEY_1", ""), os.getenv("GEMINI_API_KEY_2", "")) if k.strip()]
        g_url = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
        g_model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
        if g_keys:
            print(f"\n=== Running Gemini ({g_model}) [{tag}, delay={delay}s] ===", flush=True)
            for mod in modalities:
                summaries.append(run_provider_modality(
                    "gemini", g_url, g_keys, g_model, mod, cases, truths,
                    RUNS_DIR / f"{tag}_gemini_{mod}.jsonl", delay,
                ))
        elif args.provider == "gemini":
            raise RuntimeError("GEMINI_API_KEY_1 / GEMINI_API_KEY_2 not set in .env")

    if args.provider in ("nvidia", "all"):
        n_key = os.getenv("OTHER_API_KEY_2", "").strip() or os.getenv("NVIDIA_API_KEY", "").strip()
        n_url = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
        n_model = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
        extra = {"chat_template_kwargs": {"enable_thinking": False}} if "nemotron" in n_model.lower() else None
        if n_key:
            print(f"\n=== Running NVIDIA NIM ({n_model}) [{tag}, delay={delay}s] ===", flush=True)
            for mod in modalities:
                summaries.append(run_provider_modality(
                    "nvidia", n_url, [n_key], n_model, mod, cases, truths,
                    RUNS_DIR / f"{tag}_nvidia_{mod}.jsonl", delay, extra_body=extra,
                ))
        elif args.provider == "nvidia":
            raise RuntimeError("OTHER_API_KEY_2 / NVIDIA_API_KEY not set in .env")

    if args.provider == "other":
        o_key = os.getenv("OTHER_API_KEY", "").strip()
        o_url = os.getenv("OTHER_BASE_URL", "https://openrouter.ai/api/v1")
        o_model = os.getenv("OTHER_MODEL", "openai/gpt-4.1")
        if not o_key:
            raise RuntimeError("OTHER_API_KEY not set in .env")
        print(f"\n=== Running Other Provider ({o_model}) [{tag}, delay={delay}s] ===", flush=True)
        for mod in modalities:
            summaries.append(run_provider_modality(
                "other", o_url, [o_key], o_model, mod, cases, truths,
                RUNS_DIR / f"{tag}_other_{mod}.jsonl", delay,
            ))

    md = format_markdown_table(summaries)
    print("\n" + md + "\n", flush=True)
    astg = summaries[0]
    raw_p = [exact_mcnemar_pvalue(astg.predictions, s.predictions) for s in summaries[1:]]
    adj_p = holm_bonferroni(raw_p)
    print("Paired Exact McNemar vs ASTG (Holm-Bonferroni):", flush=True)
    for i, s in enumerate(summaries[1:]):
        print(f"  {s.method}: p_raw={raw_p[i]:.3e}, p_holm={adj_p[i]:.3e}", flush=True)

    summary_out = RUNS_DIR / f"{tag}_{args.provider}_summary.md"
    summary_out.parent.mkdir(parents=True, exist_ok=True)
    summary_out.write_text(md + "\n", encoding="utf-8")
    print(f"\n[OK] Saved combined summary table to {summary_out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
