#!/usr/bin/env python3
"""Sustained load against POST /chat, to show ECS target-tracking autoscaling.

The service scales out when average CPU stays above 50 percent. This script prints one progress
line every 10 seconds (requests per second, errors, latency, and the ECS task count when the
AWS CLI is available), so it is clear how far along the test is.

Only the standard library is used, so it runs anywhere:

    python3 scripts/load_test.py --url http://<alb-dns-name> --duration 600 --concurrency 60
"""

from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time
import urllib.error
import urllib.request

INTERVAL_SECONDS = 10


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * pct / 100))
    return ordered[index]


class Stats:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.ok = 0
        self.errors = 0
        self.latencies_ms: list[float] = []

    def record(self, ok: bool, elapsed_ms: float) -> None:
        with self.lock:
            if ok:
                self.ok += 1
            else:
                self.errors += 1
            self.latencies_ms.append(elapsed_ms)

    def drain(self) -> tuple[int, int, list[float]]:
        with self.lock:
            snapshot = (self.ok, self.errors, self.latencies_ms)
            self.ok, self.errors, self.latencies_ms = 0, 0, []
        return snapshot


def worker(url: str, stop: threading.Event, stats: Stats) -> None:
    body = json.dumps({"message": "load test"}).encode()
    headers = {"Content-Type": "application/json"}
    while not stop.is_set():
        started = time.perf_counter()
        ok = False
        try:
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
                response.read()
                ok = 200 <= response.status < 300
        except (urllib.error.URLError, TimeoutError, OSError):
            ok = False
        stats.record(ok, (time.perf_counter() - started) * 1000)


def ecs_task_counts(cluster: str, service: str) -> str:
    """Return 'running/desired' from the AWS CLI, or '-' if it is not available."""
    try:
        result = subprocess.run(
            [
                "aws",
                "ecs",
                "describe-services",
                "--cluster",
                cluster,
                "--services",
                service,
                "--query",
                "services[0].[runningCount,desiredCount]",
                "--output",
                "text",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        running, desired = result.stdout.split()
        return f"{running}/{desired}"
    except (OSError, subprocess.SubprocessError, ValueError):
        return "-"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--url", required=True, help="base URL of the service, for example http://<alb-dns-name>"
    )
    parser.add_argument("--duration", type=int, default=600, help="seconds to run (default 600)")
    parser.add_argument("--concurrency", type=int, default=60, help="parallel clients (default 60)")
    parser.add_argument(
        "--cluster", default="chat-dev", help="ECS cluster, for the task count column"
    )
    parser.add_argument("--service", default="app", help="ECS service, for the task count column")
    args = parser.parse_args()

    target = args.url.rstrip("/") + "/chat"
    stats = Stats()
    stop = threading.Event()
    threads = [
        threading.Thread(target=worker, args=(target, stop, stats), daemon=True)
        for _ in range(args.concurrency)
    ]
    print(f"Load test: {args.concurrency} clients for {args.duration}s against {target}")
    started = time.monotonic()
    for thread in threads:
        thread.start()

    total_ok = total_errors = 0
    last_tick = started
    try:
        while True:
            remaining = args.duration - (time.monotonic() - started)
            if remaining <= 0:
                break
            time.sleep(min(INTERVAL_SECONDS, remaining))
            now = time.monotonic()
            interval, last_tick = now - last_tick, now
            ok, errors, latencies = stats.drain()
            total_ok += ok
            total_errors += errors
            rps = (ok + errors) / interval
            print(
                f"[{int(now - started):>4}s/{args.duration}s] {rps:6.1f} req/s  "
                f"errors {errors:>4}  p50 {percentile(latencies, 50):6.0f} ms  "
                f"p95 {percentile(latencies, 95):6.0f} ms  "
                f"tasks running/desired {ecs_task_counts(args.cluster, args.service)}",
                flush=True,
            )
    except KeyboardInterrupt:
        print("Interrupted, stopping clients")
    finally:
        stop.set()

    print(f"Done. {total_ok} successful requests, {total_errors} errors.")


if __name__ == "__main__":
    main()
