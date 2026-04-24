async def test_patch_affected_artifacts_happy_path(client):
    # Create with one artifact
    payload = {
        "title": "Test Artifacts",
        "description": "Testing affected artifacts",
        "entry_point": "prompt",
        "requested_by": "tester",
        "affected_artifacts": ["Custom.FieldA"],
    }
    created = (await client.post("/change-sets", json=payload)).json()
    # Update to two artifacts
    resp = await client.patch(
        f"/change-sets/{created['id']}/affected-artifacts",
        json={"affected_artifacts": ["Custom.FieldA", "Custom.FieldB"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["affected_artifacts"] == ["Custom.FieldA", "Custom.FieldB"]

    # Confirm persisted
    fetched = (await client.get(f"/change-sets/{created['id']}"))
    assert fetched.status_code == 200
    assert fetched.json()["affected_artifacts"] == ["Custom.FieldA", "Custom.FieldB"]


async def test_patch_affected_artifacts_empty_list_clears(client):
    payload = {
        "title": "Clear Artifacts",
        "description": "Clearing artifacts",
        "entry_point": "prompt",
        "requested_by": "tester",
        "affected_artifacts": ["Custom.ToRemove"],
    }
    created = (await client.post("/change-sets", json=payload)).json()
    resp = await client.patch(
        f"/change-sets/{created['id']}/affected-artifacts",
        json={"affected_artifacts": []},
    )
    assert resp.status_code == 200
    assert resp.json()["affected_artifacts"] == []

    fetched = (await client.get(f"/change-sets/{created['id']}"))
    assert fetched.status_code == 200
    assert fetched.json()["affected_artifacts"] == []


async def test_patch_affected_artifacts_not_found(client):
    resp = await client.patch(
        "/change-sets/00000000-0000-0000-0000-000000000000/affected-artifacts",
        json={"affected_artifacts": ["X"]},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


async def test_patch_affected_artifacts_validation_rejects_empty_item(client):
    payload = {
        "title": "Invalid Artifact",
        "description": "Testing invalid",
        "entry_point": "prompt",
        "requested_by": "tester",
    }
    created = (await client.post("/change-sets", json=payload)).json()
    # Attempt to send an empty string in the list
    resp = await client.patch(
        f"/change-sets/{created['id']}/affected-artifacts",
        json={"affected_artifacts": [""]},
    )
    assert resp.status_code == 422
