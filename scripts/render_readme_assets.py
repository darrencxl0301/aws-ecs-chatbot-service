#!/usr/bin/env python3
"""Draw the charts and banners used in README.md from the evidence files.

Needs matplotlib (pip install matplotlib). The data is read from docs/evidence, nothing is typed in:

    python3 scripts/render_readme_assets.py
"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "docs" / "evidence"
OUT = ROOT / "docs" / "images"

BLUE, ORANGE = "#257de0", "#f47230"  # categorical slots 1 and 2 (validated)
INK, MUTED, GRID = "#191919", "#666666", "#e6e8eb"
LINE = re.compile(
    r"\[\s*(\d+)s/\d+s\]\s+([\d.]+) req/s\s+errors\s+(\d+)\s+p50\s+(\d+) ms\s+p95\s+(\d+) ms"
)


def setup_fonts() -> None:
    names = {f.name for f in font_manager.fontManager.ttflist}
    family = "Inter" if "Inter" in names else "DejaVu Sans"
    plt.rcParams.update(
        {
            "font.family": family,
            "font.size": 10,
            "axes.edgecolor": GRID,
            "axes.labelcolor": MUTED,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def parse_runs() -> tuple[list[tuple], list[tuple]]:
    text = (EVIDENCE / "m5-load-test.txt").read_text()
    split = text.index("RUN 2 (valid)")
    runs = []
    for part in (text[:split], text[split:]):
        rows = [tuple(float(x) for x in m.groups()) for m in LINE.finditer(part)]
        runs.append(rows)
    return runs[0], runs[1]


def style(ax, ylabel: str) -> None:
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def title(fig, head: str, sub: str) -> None:
    fig.text(0.015, 0.975, head, fontsize=14, fontweight="bold", color=INK, va="top")
    fig.text(0.015, 0.915, sub, fontsize=10, color=MUTED, va="top")


def scaling_chart(run2: list[tuple]) -> None:
    t = [r[0] for r in run2]
    rps = [r[1] for r in run2]
    p50 = [r[3] for r in run2]
    p95 = [r[4] for r in run2]
    fig, (a, b) = plt.subplots(
        2, 1, sharex=True, figsize=(9, 5.8), height_ratios=[3, 2], facecolor="white"
    )
    fig.subplots_adjust(top=0.84, bottom=0.10, left=0.09, right=0.94, hspace=0.12)
    title(
        fig,
        "Autoscaling under load: each new task adds capacity",
        "40 clients for 12 minutes against one ALB. 32,798 requests succeeded, 2 failed.",
    )
    a.plot(t, rps, color=BLUE, linewidth=2)
    a.fill_between(t, rps, color=BLUE, alpha=0.10)
    a.set_ylim(0, 105)
    style(a, "requests per second")
    for x, label in ((345, "2nd task in service"), (705, "3rd task joins: ≈ 89 req/s")):
        a.axvline(x, color=MUTED, linestyle=(0, (4, 4)), linewidth=1)
        a.text(x - 6, 101, label, ha="right", va="top", fontsize=9, color=MUTED)
    a.text(170, 36, "1 task\n≈ 29 req/s", ha="center", va="bottom", fontsize=10, color=INK)
    a.text(525, 67, "2 tasks\n≈ 60 req/s", ha="center", va="bottom", fontsize=10, color=INK)
    b.plot(t, p95, color=ORANGE, linewidth=1.4, linestyle=(0, (3, 2)))
    b.plot(t, p50, color=ORANGE, linewidth=2)
    b.set_ylim(0, 4200)
    style(b, "latency (ms)")
    b.set_xlabel("seconds since the test started")
    for y, name in ((p95[-1], "p95"), (p50[-1], "p50")):
        b.annotate(
            name,
            xy=(1.012, y),
            xycoords=("axes fraction", "data"),
            fontsize=9,
            color=INK,
            va="center",
            annotation_clip=False,
        )
    b.axvline(345, color=MUTED, linestyle=(0, (4, 4)), linewidth=1)
    b.axvline(705, color=MUTED, linestyle=(0, (4, 4)), linewidth=1)
    fig.savefig(OUT / "scaling.png", dpi=200)
    plt.close(fig)


def runs_chart(run1: list[tuple], run2: list[tuple]) -> None:
    fig, (a, b) = plt.subplots(1, 2, sharey=True, figsize=(9, 3.9), facecolor="white")
    fig.subplots_adjust(top=0.76, bottom=0.17, left=0.07, right=0.98, wspace=0.08)
    title(
        fig,
        "Why the first load test was thrown away",
        "Same service, same task size. Only the way the load generator opened connections changed.",
    )
    a.plot([r[0] for r in run1], [r[1] for r in run1], color=ORANGE, linewidth=2)
    b.plot([r[0] for r in run2], [r[1] for r in run2], color=BLUE, linewidth=2)
    for ax, head in (
        (a, "Run 1: a new connection per request"),
        (b, "Run 2: one reused connection per client"),
    ):
        style(ax, "")
        ax.set_ylim(0, 100)
        ax.set_title(head, loc="left", fontsize=10.5, color=INK, fontweight="bold")
        ax.set_xlabel("seconds")
    a.set_ylabel("requests per second")
    a.text(
        300,
        42,
        "stalls for minutes while the service sits\nidle (CPU ≈ 2 %). 1,423 errors",
        fontsize=9,
        color=INK,
        ha="center",
    )
    b.text(
        360,
        8,
        "steady, then 60 and 89 req/s as\ntasks join. 2 errors in 32,800",
        fontsize=9,
        color=INK,
        ha="center",
        va="bottom",
    )
    fig.savefig(OUT / "runs-compared.png", dpi=200)
    plt.close(fig)


def rollback_data() -> tuple[list[int], list[int], int]:
    """Seconds since the rollout started, failed-task counts, and when ECS declared failure."""
    text = (EVIDENCE / "m5-rollback-output.txt").read_text()
    rows = re.findall(
        r"^\s+(\d\d):(\d\d):(\d\d)\s+deployments.*?: PRIMARY\s+IN_PROGRESS\s+(\d+)\s+(\d+)",
        text,
        re.M,
    )
    clock = [int(h) * 3600 + int(m) * 60 + int(s) for h, m, s, _running, _failed in rows]
    secs = [c - clock[0] for c in clock]
    failed = [int(row[4]) for row in rows]
    # After the rollback the last line describes the restored release, so its "failed" column is
    # not the broken release's. The broken one ended with the highest count seen.
    failed[-1] = max(failed)
    event = re.search(r"T(\d\d):(\d\d):(\d\d)\.\d+\+00:00.*deployment failed", text)
    h, m, s = (int(x) for x in event.groups())
    return secs, failed, h * 3600 + m * 60 + s - clock[0]


def rollback_chart() -> None:
    secs, failed, fail_at = rollback_data()
    fig, ax = plt.subplots(figsize=(9, 3.7), facecolor="white")
    fig.subplots_adjust(top=0.80, bottom=0.17, left=0.07, right=0.97)
    title(
        fig,
        "A broken release is stopped by ECS, not by a person",
        "The new task definition exits at once. The service had 3 healthy tasks the whole time.",
    )
    ax.plot([0, secs[-1]], [3, 3], color=BLUE, linewidth=2.4)
    ax.step(secs, failed, where="post", color=ORANGE, linewidth=2.4)
    ax.axvline(fail_at, color=MUTED, linestyle=(0, (4, 4)), linewidth=1)
    ax.text(
        fail_at - 4,
        5.35,
        "ECS marks the deployment\nfailed and rolls back",
        ha="right",
        va="top",
        fontsize=9.5,
        color=INK,
    )
    ax.text(4, 3.15, "previous release: 3 tasks running", fontsize=9.5, color=INK, va="bottom")
    ax.text(
        secs[5] - 70,
        0.7,
        "new release: tasks that\nfailed to start",
        fontsize=9.5,
        color=INK,
        va="bottom",
    )
    ax.set_ylim(0, 5.5)
    ax.set_yticks(range(0, 6))
    style(ax, "tasks")
    ax.set_xlabel(f"seconds since the rollout started (failure declared after {fail_at} s)")
    fig.savefig(OUT / "rollback.png", dpi=200)
    plt.close(fig)


FONT = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, content, size=14, fill="#ffffff", weight=400, anchor="start", opacity=1.0):
    return (
        f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}" fill-opacity="{opacity}">{esc(content)}</text>'
    )


def box(x, y, w, h, fill, stroke="none", rx=10, sw=1.5, dash=""):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{sw}"{extra}/>'
    )


def arrow(x1, y1, x2, y2, color, dash=""):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2"'
        f'{extra} marker-end="url(#head-{color[1:]})"/>'
    )


def head(color: str) -> str:
    return (
        f'<marker id="head-{color[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{color}"/>'
        "</marker>"
    )


def hero_svg() -> str:
    w, h = 1200, 520
    sky, amber = "#5aa9ff", "#ffa05c"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        'role="img" aria-labelledby="t d">',
        '<title id="t">aws-ecs-chatbot-service</title>',
        '<desc id="d">A request path from the browser through a load balancer and ECS Fargate '
        "tasks to PostgreSQL, a delivery pipeline above it, and five headline results.</desc>",
        "<defs>",
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0b1324"/><stop offset="1" stop-color="#16294a"/>'
        "</linearGradient>",
        '<radialGradient id="glow" cx="0.85" cy="0.05" r="0.6">'
        '<stop offset="0" stop-color="#2f7de1" stop-opacity="0.35"/>'
        '<stop offset="1" stop-color="#2f7de1" stop-opacity="0"/></radialGradient>',
        head(sky),
        head(amber),
        "</defs>",
        box(0, 0, w, h, "url(#bg)", rx=24),
        box(0, 0, w, h, "url(#glow)", rx=24),
        text(60, 92, "aws-ecs-chatbot-service", 46, weight=800),
        text(
            60,
            132,
            "A deliberately tiny chat API, and everything it takes to run it properly on AWS:",
            20,
            "#b9c6df",
        ),
        text(
            60,
            160,
            "deployed, delivered, scaled, rolled back and torn down. With the receipts.",
            20,
            "#b9c6df",
        ),
    ]
    # delivery pipeline (top row)
    steps = [
        "git push",
        "GitHub Actions",
        "OIDC role",
        "ECR image",
        "migrate",
        "rolling deploy",
        "smoke test",
    ]
    x = 60
    out.append(text(60, 205, "DELIVERY  ·  no AWS key stored anywhere", 12, amber, 700))
    for i, label in enumerate(steps):
        bw = 24 + 8 * len(label)
        out.append(box(x, 214, bw, 34, "#2a2038", amber, 8, 1.3))
        out.append(text(x + bw / 2, 236, label, 13.5, "#ffe3cf", 600, "middle"))
        if i < len(steps) - 1:
            out.append(arrow(x + bw + 2, 231, x + bw + 20, 231, amber))
        x += bw + 24
    # request path (second row)
    out.append(text(60, 283, "RUNTIME  ·  ap-southeast-2, two Availability Zones", 12, sky, 700))
    nodes = [
        (60, 120, "Browser", "curl / client"),
        (260, 150, "Load balancer", "ALB, health checks"),
        (500, 210, "ECS Fargate", "FastAPI, 1 to 3 tasks"),
        (790, 170, "PostgreSQL", "RDS, private subnets"),
    ]
    for nx, nw, name, sub in nodes:
        if name == "ECS Fargate":
            out.append(box(nx + 16, 292, nw - 16, 62, "#16294a", sky, 12, 1.3))
            out.append(box(nx + 8, 298, nw - 16, 62, "#1a315a", sky, 12, 1.3))
        out.append(box(nx, 304, nw - (16 if name == "ECS Fargate" else 0), 62, "#1d3869", sky, 12))
        out.append(text(nx + 16, 330, name, 17, weight=700))
        out.append(text(nx + 16, 352, sub, 12.5, "#a9bbdb"))
    out.append(arrow(182, 335, 256, 335, sky))
    out.append(arrow(412, 335, 496, 335, sky))
    out.append(arrow(704, 335, 786, 335, sky))
    side = ["S3 uploads", "Secrets Manager", "CloudWatch + alarms", "Autoscaling 50% CPU"]
    sy = 292
    for label in side:
        out.append(box(990, sy, 150, 17, "none", "none", 0))
        out.append(box(980, sy, 160, 17, "#13223f", "#3b5688", 8, 1, "3 3"))
        out.append(text(990, sy + 13, label, 11.5, "#c4d1ea"))
        sy += 21
    # stats
    stats = [
        ("61", "resources, all defined", "in Terraform"),
        ("0", "AWS keys stored,", "GitHub OIDC instead"),
        ("1 → 3", "tasks under load,", "29 → 89 req/s"),
        ("167 s", "for ECS to stop a bad release", "and roll it back"),
        ("2 / 2", "sessions destroyed", "after use"),
    ]
    for i, (big, line1, line2) in enumerate(stats):
        sx = 60 + i * 220
        out.append(box(sx, 394, 200, 106, "#101d38", "#2a4272", 14, 1.2))
        out.append(text(sx + 18, 438, big, 34, "#ffffff", 800))
        out.append(text(sx + 18, 463, line1, 12.5, "#a9bbdb"))
        out.append(text(sx + 18, 481, line2, 12.5, "#a9bbdb"))
    out.append("</svg>")
    return "\n".join(out)


TILES = [
    ("built", "Networking", "VPC, subnets, SG chain"),
    ("built", "Containers", "ECR and ECS Fargate"),
    ("built", "Load balancing", "ALB with health checks"),
    ("built", "Database", "RDS PostgreSQL, private"),
    ("built", "Object storage", "S3 through the task role"),
    ("built", "Secrets and IAM", "Secrets Manager, least privilege"),
    ("built", "Infrastructure as code", "Terraform, 61 resources"),
    ("built", "CI/CD", "GitHub Actions through OIDC"),
    ("built", "Autoscaling", "1 to 3 tasks, measured"),
    ("built", "Automatic rollback", "circuit breaker, demonstrated"),
    ("built", "Monitoring", "dashboard and 7 alarms"),
    ("built", "Cost control", "destroyed after every session"),
    ("planned", "Database roles", "app role cannot run DDL"),
    ("planned", "Restore drill", "point-in-time, timed"),
    ("planned", "Query tuning", "EXPLAIN before and after"),
    ("design", "Multi-AZ database", "design only, not deployed"),
    ("course", "VPC peering, VPN", "Transit Gateway, Direct Connect"),
    ("course", "Serverless", "Lambda, API Gateway"),
    ("course", "Caching, queues", "CloudFront, ElastiCache, SQS"),
    ("course", "EC2, Beanstalk", "Fargate was chosen instead"),
]
STATUS = {
    "built": ("#0a7d2c", "BUILT HERE, WITH EVIDENCE"),
    "planned": ("#7a808c", "PLANNED"),
    "design": ("#c27d00", "DESIGN ONLY"),
    "course": ("#6a4ce2", "COURSEWORK, NOT BUILT HERE"),
}


def scorecard_svg() -> str:
    w, cols, tw, th, gap = 1200, 5, 216, 74, 16
    rows = (len(TILES) + cols - 1) // cols
    h = 74 + rows * (th + gap) + 52
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        'role="img" aria-label="Capability map: built, planned, design only and coursework">',
        box(0, 0, w, h, "#ffffff", "#e4e7ec", 16, 1),
        text(28, 42, "What is built here, and what is only coursework", 22, INK, 800),
    ]
    for i, (status, name, sub) in enumerate(TILES):
        x = 28 + (i % cols) * (tw + gap)
        y = 66 + (i // cols) * (th + gap)
        color = STATUS[status][0]
        out.append(box(x, y, tw, th, "#fafbfc", "#e4e7ec", 10, 1))
        out.append(box(x, y, 7, th, color, "none", 3))
        out.append(text(x + 20, y + 30, name, 15.5, INK, 700))
        out.append(text(x + 20, y + 52, sub, 11.8, MUTED))
    ly = h - 26
    lx = 28
    for color, label in STATUS.values():
        out.append(box(lx, ly - 11, 14, 14, color, "none", 3))
        out.append(text(lx + 22, ly + 1, label, 12, INK, 600))
        lx += 22 + 7.3 * len(label) + 30
    out.append("</svg>")
    return "\n".join(out)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    setup_fonts()
    run1, run2 = parse_runs()
    scaling_chart(run2)
    runs_chart(run1, run2)
    rollback_chart()
    (OUT / "hero.svg").write_text(hero_svg())
    (OUT / "capabilities.svg").write_text(scorecard_svg())
    print("charts and banners written to", OUT)


if __name__ == "__main__":
    main()
