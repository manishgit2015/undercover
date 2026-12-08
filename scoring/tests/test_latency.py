import pytest
from fastapi.testclient import TestClient

from backend.main import app
from scoring import latency


def test_every_read_is_timed(client):
    times = latency.measure(client, 16)
    assert len(times) == 16
    assert all(t > 0 for t in times)


@pytest.mark.parametrize(
    ("share", "expected"), [(0.5, 5.0), (0.95, 10.0), (0.1, 1.0), (0.0, 1.0)]
)
def test_percentile(share, expected):
    times = [float(n) for n in range(10, 0, -1)]
    assert latency.percentile(times, share) == expected


@pytest.mark.parametrize(("delay", "code"), [(0.0, 0), (0.3, 1)])
def test_the_command_reports_against_the_target(
    monkeypatch, capsys, client, delay, code
):
    monkeypatch.setattr(latency.httpx, "Client", lambda **kwargs: TestClient(app))
    monkeypatch.setattr(latency, "measure", lambda client, count: [delay] * count)
    assert latency.main() == code
    assert capsys.readouterr().out.startswith("1000 reads: p50")
