#!/usr/bin/env python3
"""EDIT H 루틴을 Claude API 크레딧으로 돌릴 때 쓴 토큰·비용을 남기고, 크레딧을 다 쓰기 전에 멈춘다
(.github/workflows/claude-api.yml, 2026-12-19 운영자 'EDIT H 자동화에 써줘' — 받은 API 크레딧 200달러).

  python3 automation/api_usage.py record --task retro --date 2026-12-19 --file claude-execution-output.json [--run-id N]
      # Claude Code 실행 기록(JSON)의 마지막 결과에서 비용·토큰을 읽어 automation/api_usage/{YYYY-MM}.jsonl 에 한 줄 더한다
  python3 automation/api_usage.py status       # 지금까지 쓴 돈·남은 크레딧·작업별 평균
  python3 automation/api_usage.py guard        # 남은 크레딧이 한 번 돌리기에 모자라면 종료 코드 3 (워크플로가 실행을 건너뛴다)

비용은 Claude Code 가 계산한 total_cost_usd 를 그대로 쓴다(공식 단가 기준 추정 — 실제 청구는 Claude Console 의 사용량 화면이 정답).
API 키나 응답 본문은 적지 않는다. 숫자만 남긴다.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "automation" / "api_usage"
KST = dt.timezone(dt.timedelta(hours=9))
DEFAULT_BUDGET = 200.0   # 운영자가 받은 API 크레딧(USD). config.json 의 api_budget_usd 가 있으면 그 값
RESERVE = 6.0            # 한 번 더 돌릴 여유 — 지금 가장 비싼 작업(개선) 한 번이 약 4.4달러


def budget():
    try:
        cfg = json.loads((ROOT / "automation" / "config.json").read_text(encoding="utf-8"))
        return float(cfg.get("api_budget_usd", DEFAULT_BUDGET))
    except (OSError, ValueError):
        return DEFAULT_BUDGET


def read_result(path):
    """실행 기록에서 type == 'result' 인 마지막 항목. 없으면 None."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    items = data if isinstance(data, list) else [data]
    results = [x for x in items if isinstance(x, dict) and x.get("type") == "result"]
    return results[-1] if results else None


def make_line(result, task, date, run_id="", model=""):
    u = result.get("usage") or {}
    return {
        "at": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "date": date,
        "task": task,
        "model": model,
        "cost_usd": round(float(result.get("total_cost_usd") or 0), 4),
        "input_tokens": int(u.get("input_tokens") or 0),
        "cache_write_tokens": int(u.get("cache_creation_input_tokens") or 0),
        "cache_read_tokens": int(u.get("cache_read_input_tokens") or 0),
        "output_tokens": int(u.get("output_tokens") or 0),
        "turns": int(result.get("num_turns") or 0),
        "ok": not result.get("is_error", False),
        "run_id": str(run_id or ""),
    }


def all_lines():
    out = []
    for f in sorted(LOG_DIR.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def spent():
    return round(sum(float(x.get("cost_usd") or 0) for x in all_lines()), 4)


def cmd_record(a):
    result = read_result(a.file)
    if result is None:
        print("실행 기록에 결과가 없습니다 — 비용을 적지 못했습니다(Claude Console 사용량에서 확인)")
        return 0
    line = make_line(result, a.task, a.date, a.run_id, a.model)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    f = LOG_DIR / f"{a.date[:7]}.jsonl"
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    total = spent()
    print(f"{a.task} {a.date}: ${line['cost_usd']:.2f} (입력 {line['input_tokens'] + line['cache_write_tokens'] + line['cache_read_tokens']:,} · "
          f"출력 {line['output_tokens']:,} 토큰) — 지금까지 ${total:.2f} / ${budget():.0f}")
    return 0


def cmd_status(_a):
    lines = all_lines()
    total = spent()
    b = budget()
    print(f"지금까지 ${total:.2f} 썼고 ${max(b - total, 0):.2f} 남았습니다(크레딧 ${b:.0f}).")
    by = {}
    for x in lines:
        by.setdefault(x.get("task", "?"), []).append(float(x.get("cost_usd") or 0))
    for task, costs in sorted(by.items()):
        print(f"- {task}: {len(costs)}번, 평균 ${sum(costs) / len(costs):.2f}")
    return 0


def cmd_guard(_a):
    left = budget() - spent()
    if left < RESERVE:
        print(f"남은 API 크레딧 ${left:.2f} — 한 번 돌리기에 모자라 이번 실행을 건너뜁니다")
        return 3
    print(f"남은 API 크레딧 ${left:.2f}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--task", required=True)
    r.add_argument("--date", required=True)
    r.add_argument("--file", required=True)
    r.add_argument("--run-id", default="")
    r.add_argument("--model", default="")
    sub.add_parser("status")
    sub.add_parser("guard")
    a = ap.parse_args(argv)
    return {"record": cmd_record, "status": cmd_status, "guard": cmd_guard}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
