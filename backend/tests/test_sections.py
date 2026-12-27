"""The policy wording and the claims manual, a section at a time."""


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
