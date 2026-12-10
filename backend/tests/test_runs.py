from backend.tests.test_workflow import start


def start_run(client, cap=5, model="stub-model"):
    return client.post("/api/runs", json={"cap": cap, "model": model})


def write(client, run_id, *todos):
    items = [{"content": content, "status": status} for content, status in todos]
    return client.post(f"/api/runs/{run_id}/todos", json={"todos": items})


def finish(client, run_id, summary="Worked 2 claims."):
    return client.post(f"/api/runs/{run_id}/finish", json={"summary": summary})


def test_no_run_yet(client):
    response = client.get("/api/runs/latest")
    assert response.status_code == 404
    assert response.json()["detail"] == "No run yet"


def test_start_run(client):
    run = start_run(client, cap=5, model="deepseek/deepseek-v4.1-flash").json()
    assert run["cap"] == 5
    assert run["model"] == "deepseek/deepseek-v4.1-flash"
    assert run["status"] == "running"
    assert run["started_at"]
    assert (run["summary"], run["finished_at"], run["todos"]) == (None, None, [])
    assert client.get("/api/runs/latest").json() == run


def test_a_run_needs_a_cap_of_at_least_one_and_a_model(client):
    assert start_run(client, cap=0).status_code == 422
    assert start_run(client, model="").status_code == 422


def test_a_new_run_recovers_the_one_that_stopped(client):
    first = start_run(client).json()
    start(client, "CLM-1001")
    second = start_run(client).json()
    assert client.get("/api/runs/latest").json()["run_id"] == second["run_id"]
    assert write(client, first["run_id"], ("Old", "to_do")).status_code == 409
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["failures"], claim["failure"]) == (
        "waiting",
        1,
        "The run working it stopped partway",
    )


def test_write_todos_replaces_the_list_in_order(client):
    run_id = start_run(client).json()["run_id"]
    write(client, run_id, ("Work CLM-1001", "in_progress"), ("Work CLM-1002", "to_do"))
    run = write(
        client,
        run_id,
        ("Work CLM-1001", "done"),
        ("Work CLM-1002", "left_for_handler"),
        ("Check for missed claims", "to_do"),
    ).json()
    assert run["todos"] == [
        {"content": "Work CLM-1001", "status": "done"},
        {"content": "Work CLM-1002", "status": "left_for_handler"},
        {"content": "Check for missed claims", "status": "to_do"},
    ]
    assert client.get("/api/runs/latest").json()["todos"] == run["todos"]


def test_a_todo_needs_a_known_status_and_a_running_run(client):
    run_id = start_run(client).json()["run_id"]
    assert write(client, run_id, ("Work CLM-1001", "started")).status_code == 422
    assert write(client, run_id, ("", "to_do")).status_code == 422
    assert write(client, 99, ("Work CLM-1001", "to_do")).status_code == 404
    finish(client, run_id)
    assert write(client, run_id, ("Work CLM-1001", "done")).status_code == 409


def test_finish_run(client):
    run_id = start_run(client).json()["run_id"]
    run = finish(client, run_id, "Worked 2 claims: 1 approve, 1 refer.").json()
    assert run["status"] == "finished"
    assert run["summary"] == "Worked 2 claims: 1 approve, 1 refer."
    assert run["finished_at"]
    assert finish(client, run_id).status_code == 409
    assert finish(client, 99).status_code == 404
    assert (
        client.post(f"/api/runs/{run_id}/finish", json={"summary": ""}).status_code
        == 422
    )


def test_list_sections(client):
    sections = client.get("/api/sections").json()
    wording = [s for s in sections if s["document"] == "wording"]
    manual = [s for s in sections if s["document"] == "manual"]
    assert [s["number"] for s in wording] == list(range(1, 13))
    assert [s["number"] for s in manual] == list(range(1, 15))
    assert len(sections) == 26
    assert wording[9] == {
        "document": "wording",
        "number": 10,
        "title": "How we work out your payment",
    }
    assert manual[8]["title"] == "Repeat claims"


def test_read_section(client):
    section = client.get("/api/sections/manual/9").json()
    assert section["title"] == "Repeat claims"
    assert section["text"]
    assert "## " not in section["text"]
    assert client.get("/api/sections/manual/15").status_code == 404
    assert client.get("/api/sections/handbook/1").status_code == 404
