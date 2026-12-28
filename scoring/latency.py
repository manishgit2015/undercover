"""Time the backend's reads: uv run -m scoring.latency (NFR-PERF-02)"""

import math
import sys
import time

import httpx

from scoring.score import BACKEND_URL

READS = (
    "/api/claims",
    "/api/claims/CLM-1001",
    "/api/claims/CLM-1001/steps",
    "/api/policies/POL-2001",
    "/api/customers/CUS-3001/claims",
    "/api/sections",
    "/api/configurations/current",
    "/api/health",
)
TARGET_P95_SECONDS = 0.2


def measure(client: httpx.Client, count: int) -> list[float]:
    """Send count reads, cycling through the read operations, and time each one."""
    times = []
    for n in range(count):
        started = time.perf_counter()
        client.get(READS[n % len(READS)]).raise_for_status()
        times.append(time.perf_counter() - started)
    return times


def percentile(times: list[float], share: float) -> float:
    """The time that share of the reads came in under."""
    ordered = sorted(times)
    return ordered[max(math.ceil(share * len(ordered)) - 1, 0)]


def main() -> int:
    """Time 1,000 reads against the running backend, and say how they did."""
    with httpx.Client(base_url=BACKEND_URL, timeout=30) as client:
        times = measure(client, 1000)
    p50, p95 = percentile(times, 0.5), percentile(times, 0.95)
    print(
        f"{len(times)} reads: p50 {p50 * 1000:.1f} ms, p95 {p95 * 1000:.1f} ms "
        f"(target p95 under {TARGET_P95_SECONDS * 1000:.0f} ms)"
    )
    return 0 if p95 < TARGET_P95_SECONDS else 1


if __name__ == "__main__":
    sys.exit(main())
