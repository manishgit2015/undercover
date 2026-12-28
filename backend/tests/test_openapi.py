import re


def test_every_operation_follows_the_api_rules(client):
    schema = client.get("/openapi.json").json()
    models = schema["components"]["schemas"]
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            name = f"{method.upper()} {path}"
            assert operation.get("operationId"), name
            description = operation.get("description", "")
            assert description, name
            assert "\n" not in description, name
            for parameter in operation.get("parameters", []):
                assert parameter["required"], name
            if "requestBody" in operation:
                body = operation["requestBody"]
                assert body["required"], name
                ref = body["content"]["application/json"]["schema"]["$ref"]
                model = models[ref.split("/")[-1]]
                assert set(model["properties"]) == set(model["required"]), name


def test_nothing_writes_the_instructions_or_the_wording(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert not [path for path in paths if re.search("wording|instructions", path)]
    read_only = [p for p in paths if re.search("configurations|recipes|sections", p)]
    assert len(read_only) == 8
    for path in read_only:
        assert list(paths[path]) == ["get"], path
        for method in ("post", "put", "patch", "delete"):
            sent = re.sub(r"{\w+}", "1", path)
            assert client.request(method, sent, json={}).status_code == 405, path
