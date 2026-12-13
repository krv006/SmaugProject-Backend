"""JSON loglarni o'qish, filtrlash va xulosa chiqarish. Sozlamalarsiz (.env'siz) ham ishlaydi.

python -m app.core.log_parser app.log
docker compose logs --no-log-prefix api | python -m app.core.log_parser --status 5xx --show
"""

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

Entry = dict[str, Any]

_ID_SEGMENT = re.compile(r"/(?:\d+|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})(?=/|$)")
_TOP = 10


def parse_line(line: str) -> Entry | None:
    """Qatordan log yozuvini ajratadi. `api-1  | {...}` kabi prefikslar tashlab yuboriladi."""
    start = line.find("{")
    if start < 0:
        return None
    try:
        entry = json.loads(line[start:])
    except json.JSONDecodeError:
        return None
    if not isinstance(entry, dict) or "level" not in entry or "msg" not in entry:
        return None
    return entry


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _matches(entry: Entry, args: argparse.Namespace) -> bool:
    status = str(entry.get("status", ""))
    if args.status:
        wanted = args.status.lower()
        if not (status == wanted or (wanted.endswith("xx") and status[:1] == wanted[0])):
            return False
    if args.level and entry["level"] != args.level.upper():
        return False
    if args.path and args.path not in str(entry.get("path", "")):
        return False
    if args.ip and entry.get("ip") != args.ip:
        return False
    if args.user and entry.get("user_id") != args.user:
        return False
    if args.request_id and entry.get("request_id") != args.request_id:
        return False
    if args.min_ms is not None and entry.get("duration_ms", -1) < args.min_ms:
        return False
    return not (args.since and ("ts" not in entry or _parse_time(entry["ts"]) < args.since))


def summarize(entries: Iterable[Entry]) -> dict[str, Any]:
    total = errors = requests = 0
    statuses: Counter[str] = Counter()
    ips: Counter[str] = Counter()
    auth_failures: Counter[str] = Counter()
    durations: defaultdict[str, list[float]] = defaultdict(list)

    for entry in entries:
        total += 1
        errors += entry["level"] in ("ERROR", "CRITICAL")
        if entry["msg"] != "request":
            continue
        requests += 1
        status = int(entry.get("status", 0))
        statuses[f"{status // 100}xx"] += 1
        ip = entry.get("ip") or "unknown"
        ips[ip] += 1
        if status in (401, 429):
            auth_failures[ip] += 1
        path = _ID_SEGMENT.sub("/{id}", str(entry.get("path", "")))
        durations[f"{entry.get('method', '')} {path}"].append(entry.get("duration_ms", 0))

    paths: list[Entry] = []
    for path, values in durations.items():
        values.sort()
        paths.append(
            {
                "path": path,
                "count": len(values),
                "avg_ms": round(sum(values) / len(values), 1),
                "p95_ms": values[math.ceil(len(values) * 0.95) - 1],
                "max_ms": values[-1],
            }
        )
    paths.sort(key=lambda p: p["p95_ms"], reverse=True)

    return {
        "entries": total,
        "requests": requests,
        "errors": errors,
        "status": dict(sorted(statuses.items())),
        "top_ips": dict(ips.most_common(_TOP)),
        "auth_failures_by_ip": dict(auth_failures.most_common(_TOP)),
        "slowest_paths": paths[:_TOP],
    }


def _format_summary(summary: dict[str, Any]) -> str:
    def pairs(data: dict[str, int]) -> str:
        return ", ".join(f"{k}: {v}" for k, v in data.items()) or "-"

    lines = [
        f"Yozuvlar: {summary['entries']} (o'tkazib yuborilgan qatorlar: {summary['skipped']})",
        f"So'rovlar: {summary['requests']}, xatolar: {summary['errors']}",
        f"Statuslar: {pairs(summary['status'])}",
        f"Faol IP'lar: {pairs(summary['top_ips'])}",
        f"401/429 IP bo'yicha: {pairs(summary['auth_failures_by_ip'])}",
        "Eng sekin yo'llar (p95 / o'rtacha / max, ms; soni):",
    ]
    lines += [
        f"  {p['p95_ms']} / {p['avg_ms']} / {p['max_ms']}  x{p['count']}  {p['path']}" for p in summary["slowest_paths"]
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.core.log_parser", description="JSON loglarni tahlil qilish")
    parser.add_argument("files", nargs="*", help="log fayllari; berilmasa stdin o'qiladi")
    parser.add_argument("--level", help="INFO, WARNING, ERROR")
    parser.add_argument("--status", help="401 yoki 5xx")
    parser.add_argument("--path", help="yo'l ichidagi matn")
    parser.add_argument("--ip")
    parser.add_argument("--user", help="user_id")
    parser.add_argument("--request-id")
    parser.add_argument("--min-ms", type=float, help="shundan sekin so'rovlar")
    parser.add_argument("--since", type=_parse_time, help="ISO vaqt; zonasiz bo'lsa UTC")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--show", action="store_true", help="xulosa o'rniga mos qatorlarni chiqarish")
    output.add_argument("--json", action="store_true", help="xulosani JSON ko'rinishida chiqarish")
    args = parser.parse_args(argv)

    skipped = 0

    def lines() -> Iterable[str]:
        if not args.files:
            yield from sys.stdin
        for name in args.files:
            with open(name, encoding="utf-8", errors="replace") as handle:
                yield from handle

    def entries() -> Iterable[Entry]:
        nonlocal skipped
        for line in lines():
            entry = parse_line(line)
            if entry is None:
                skipped += bool(line.strip())
            elif _matches(entry, args):
                yield entry

    try:
        if args.show:
            for entry in entries():
                print(json.dumps(entry, ensure_ascii=False))
            return 0
        summary = summarize(entries())
    except OSError as exc:
        print(f"Faylni o'qib bo'lmadi: {exc}", file=sys.stderr)
        return 1

    summary["skipped"] = skipped
    print(json.dumps(summary, ensure_ascii=False, indent=2) if args.json else _format_summary(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
