#!/usr/bin/env python3
"""Sustained load against POST /chat, to show ECS target-tracking autoscaling.

The service scales out when average CPU stays above 50 percent. This script prints one progress
line every 10 seconds (requests per second, errors, latency, and the ECS task count when the
AWS CLI is available), so it is clear how far along the test is.

Every client keeps one HTTP connection open and reuses it. Opening a new connection for each
request exhausts the source ports of a NAT gateway or a cloud development machine after about a
thousand requests, and the test then stalls for minutes without ever reaching the service.

Only the standard library is used, so it runs anywhere:

    python3 scripts/load_test.py --url http://<alb-dns-name> --duration 600 --concurrency 40
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse

INTERVAL_SECONDS = 10
REQUEST_TIMEOUT_SECONDS = 10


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
    """Send requests one after another over a single, reused connection."""
    parts = urllib.parse.urlsplit(url)
    secure = parts.scheme == "https"
    connection_class = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    host = parts.hostname or ""
    port = parts.port or (443 if secure else 80)
    path = parts.path or "/"
    body = json.dumps({"message": "load test"}).encode()
    headers = {"Content-Type": "application/json"}
    connection: http.client.HTTPConnection | None = None
    while not stop.is_set():
        started = time.perf_counter()
        ok = False
        try:
            if connection is None:
                connection = connection_class(host, port, timeout=REQUEST_TIMEOUT_SECONDS)
            connection.request("POST", path, body=body, headers=headers)
            response = connection.getresponse()
            response.read()
            ok = 200 <= response.status < 300
            if response.will_close:
                connection.close()
                connection = None
        except (OSError, http.client.HTTPException):
            if connection is not None:
                connection.close()
                connection = None
        stats.record(ok, (time.perf_counter() - started) * 1000)
        if not ok:
            time.sleep(0.5)  # do not hammer a service that is failing
    if connection is not None:
        connection.close()


_ecs_error_reported = False


def ecs_task_counts(cluster: str, service: str, region: str) -> str:
    """Return 'running/desired' from the AWS CLI, or '-' if it is not available."""
    global _ecs_error_reported  # noqa: PLW0603
    try:
        result = subprocess.run(
            [
                "aws",
                "ecs",
                "describe-services",
                "--region",
                region,
                "--cluster",
                cluster,
                "--services",
                service,
                "--query",
                "services[0].[runningCount,desiredCount]",
                "--output",
                "text",
                "--no-cli-pager",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        running, desired = result.stdout.split()
        return f"{running}/{desired}"
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        if not _ecs_error_reported:  # say why once, do not repeat it every 10 seconds
            _ecs_error_reported = True
            detail = getattr(error, "stderr", None) or str(error)
            print(f"(task count unavailable: {detail.strip()[:200]})", file=sys.stderr, flush=True)
        return "-"


def default_region() -> str:
    """The region Terraform deployed to, else AWS_REGION / AWS_DEFAULT_REGION, else Sydney.

    A stale AWS_DEFAULT_REGION in the terminal would otherwise point the calls at a region the
    account is not allowed to use.
    """
    try:
        result = subprocess.run(
            ["terraform", "-chdir=infrastructure/terraform", "output", "-raw", "region"],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        if result.stdout.strip():
            return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-southeast-2"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--url", required=True, help="base URL of the service, for example http://<alb-dns-name>"
    )
    parser.add_argument("--duration", type=int, default=600, help="seconds to run (default 600)")
    parser.add_argument("--concurrency", type=int, default=40, help="parallel clients (default 40)")
    parser.add_argument(
        "--cluster", default="chat-dev", help="ECS cluster, for the task count column"
    )
    parser.add_argument("--service", default="app", help="ECS service, for the task count column")
    parser.add_argument(
        "--region",
        default=default_region(),
        help="AWS region of the cluster (default: the region Terraform deployed to)",
    )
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
                f"tasks running/desired {ecs_task_counts(args.cluster, args.service, args.region)}",
                flush=True,
            )
    except KeyboardInterrupt:
        print("Interrupted, stopping clients")
    finally:
        stop.set()

    print(f"Done. {total_ok} successful requests, {total_errors} errors.")


if __name__ == "__main__":
    main()
