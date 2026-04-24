"""HTTP-level tests for /subscriptions and /notifications REST endpoints,
and for the notification fan-out triggered by a change-set status transition
to 'proposed'."""

# ---------------------------------------------------------------------------
# /subscriptions -- CRUD
# ---------------------------------------------------------------------------

async def test_create_subscription_happy_path(client):
    resp = await client.post(
        "/subscriptions",
        json={"subscriber": "alice@example.com", "artifact_prefix": "Custom."},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["subscriber"] == "alice@example.com"
    assert body["artifact_prefix"] == "Custom."
    assert "id" in body
    assert "created_at" in body


async def test_create_subscription_duplicate_returns_409(client):
    payload = {"subscriber": "alice@example.com", "artifact_prefix": "Scrum.Epic"}
    await client.post("/subscriptions", json=payload)
    resp = await client.post("/subscriptions", json=payload)
    assert resp.status_code == 409
    assert "already exists" in resp.json()["detail"].lower()


async def test_create_subscription_invalid_prefix_returns_422(client):
    resp = await client.post(
        "/subscriptions",
        json={"subscriber": "alice@example.com", "artifact_prefix": ""},
    )
    assert resp.status_code == 422


async def test_create_subscription_empty_subscriber_returns_422(client):
    resp = await client.post(
        "/subscriptions",
        json={"subscriber": "   ", "artifact_prefix": "Custom."},
    )
    assert resp.status_code == 422


async def test_list_subscriptions_returns_only_that_subscriber(client):
    await client.post(
        "/subscriptions",
        json={"subscriber": "alice@example.com", "artifact_prefix": "Custom."},
    )
    await client.post(
        "/subscriptions",
        json={"subscriber": "alice@example.com", "artifact_prefix": "Scrum."},
    )
    await client.post(
        "/subscriptions",
        json={"subscriber": "bob@example.com", "artifact_prefix": "Custom."},
    )

    resp = await client.get("/subscriptions", params={"subscriber": "alice@example.com"})
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 2
    assert all(i["subscriber"] == "alice@example.com" for i in items)


async def test_list_subscriptions_empty_when_none_exist(client):
    resp = await client.get("/subscriptions", params={"subscriber": "nobody@example.com"})
    assert resp.status_code == 200
    assert resp.json() == []


async def test_delete_subscription_happy_path(client):
    created = (
        await client.post(
            "/subscriptions",
            json={"subscriber": "alice@example.com", "artifact_prefix": "Custom."},
        )
    ).json()
    sub_id = created["id"]

    del_resp = await client.delete(f"/subscriptions/{sub_id}")
    assert del_resp.status_code == 204

    remaining = (
        await client.get("/subscriptions", params={"subscriber": "alice@example.com"})
    ).json()
    assert all(i["id"] != sub_id for i in remaining)


async def test_delete_subscription_unknown_id_returns_404(client):
    resp = await client.delete("/subscriptions/99999")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# /notifications -- list
# ---------------------------------------------------------------------------

async def test_list_notifications_empty_when_none_exist(client):
    resp = await client.get("/notifications", params={"subscriber": "nobody@example.com"})
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_notifications_missing_subscriber_param_returns_422(client):
    resp = await client.get("/notifications")
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Notification fan-out: triggered by PATCH /change-sets/{id}/status -> proposed
# ---------------------------------------------------------------------------

def _cs_payload(**overrides) -> dict:
    base = {
        "title": "Add Story Points field",
        "description": "Adds a numeric story-points field.",
        "entry_point": "prompt",
        "requested_by": "tester",
        "affected_artifacts": ["Custom.StoryPoints"],
    }
    base.update(overrides)
    return base


async def test_notification_created_for_matching_subscriber(client):
    # Seed a subscription that matches the affected artifact
    await client.post(
        "/subscriptions",
        json={"subscriber": "watcher@example.com", "artifact_prefix": "Custom."},
    )

    # Create a change set and transition it to proposed
    cs = (await client.post("/change-sets", json=_cs_payload())).json()
    patch_resp = await client.patch(
        f"/change-sets/{cs['id']}/status", json={"status": "proposed"}
    )
    assert patch_resp.status_code == 200

    # The subscriber should have received a notification
    notifs = (
        await client.get(
            "/notifications", params={"subscriber": "watcher@example.com"}
        )
    ).json()
    assert len(notifs) == 1
    n = notifs[0]
    assert n["subscriber"] == "watcher@example.com"
    assert n["change_set_id"] == cs["id"]
    assert n["change_set_title"] == cs["title"]
    assert n["event_type"] == "status_changed"
    assert n["new_status"] == "proposed"


async def test_notification_not_created_for_non_matching_subscriber(client):
    # Subscription with a prefix that does NOT match the artifact
    await client.post(
        "/subscriptions",
        json={"subscriber": "other@example.com", "artifact_prefix": "Scrum."},
    )

    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(affected_artifacts=["Custom.StoryPoints"]),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})

    notifs = (
        await client.get(
            "/notifications", params={"subscriber": "other@example.com"}
        )
    ).json()
    assert notifs == []


async def test_notification_deduped_per_subscriber(client):
    # Two subscriptions for the same subscriber, both matching the artifact
    await client.post(
        "/subscriptions",
        json={"subscriber": "alice@example.com", "artifact_prefix": "Custom."},
    )
    await client.post(
        "/subscriptions",
        json={"subscriber": "alice@example.com", "artifact_prefix": "Custom.StoryPoints"},
    )

    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(affected_artifacts=["Custom.StoryPoints"]),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})

    notifs = (
        await client.get("/notifications", params={"subscriber": "alice@example.com"})
    ).json()
    # Should be exactly one notification despite two matching subscriptions
    assert len(notifs) == 1


async def test_no_notification_when_no_affected_artifacts(client):
    await client.post(
        "/subscriptions",
        json={"subscriber": "watcher@example.com", "artifact_prefix": "Custom."},
    )

    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(affected_artifacts=[]),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})

    notifs = (
        await client.get(
            "/notifications", params={"subscriber": "watcher@example.com"}
        )
    ).json()
    assert notifs == []


async def test_no_notification_on_non_proposed_status_transition(client):
    await client.post(
        "/subscriptions",
        json={"subscriber": "watcher@example.com", "artifact_prefix": "Custom."},
    )

    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(affected_artifacts=["Custom.StoryPoints"]),
        )
    ).json()
    # Transition to proposed first (to reach approved)
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})
    # Clear notifications baseline
    notifs_after_proposed = (
        await client.get(
            "/notifications", params={"subscriber": "watcher@example.com"}
        )
    ).json()
    count_after_proposed = len(notifs_after_proposed)

    # Transition to approved -- should NOT generate a new notification
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "approved"})
    notifs_after_approved = (
        await client.get(
            "/notifications", params={"subscriber": "watcher@example.com"}
        )
    ).json()
    assert len(notifs_after_approved) == count_after_proposed


# ---------------------------------------------------------------------------
# Notification fan-out: impacted-party matching (task 111)
# ---------------------------------------------------------------------------


async def test_fan_out_impacted_party_match(client):
    """Subscriber is notified via impacted-party project-name prefix match."""
    await client.post(
        "/subscriptions",
        json={"subscriber": "alpha@example.com", "artifact_prefix": "Alpha"},
    )

    ip_payload = {
        "impacted_parties": {
            "matches": [{"project": "AlphaTeam", "team": None, "evidence": "name match"}],
            "manual_overrides": [],
        }
    }
    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(affected_artifacts=["Unrelated"], change_payload=ip_payload),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})

    notifs = (
        await client.get("/notifications", params={"subscriber": "alpha@example.com"})
    ).json()
    assert len(notifs) == 1
    assert notifs[0]["event_type"] == "impacted_party_match"


async def test_fan_out_impacted_party_manual_override(client):
    """Subscriber is notified when the match comes from manual_overrides rather than matches."""
    await client.post(
        "/subscriptions",
        json={"subscriber": "beta@example.com", "artifact_prefix": "BetaProj"},
    )

    ip_payload = {
        "impacted_parties": {
            "matches": [],
            "manual_overrides": [
                {"project": "BetaProject", "team": None, "evidence": "manual override"}
            ],
        }
    }
    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(
                affected_artifacts=["Unrelated"], change_payload=ip_payload
            ),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})

    notifs = (
        await client.get("/notifications", params={"subscriber": "beta@example.com"})
    ).json()
    assert len(notifs) == 1
    assert notifs[0]["event_type"] == "impacted_party_match"


async def test_fan_out_combined_artifact_and_impacted_party_no_duplicate(client):
    """A subscriber matching BOTH artifact-prefix and impacted-party receives exactly one notification."""
    await client.post(
        "/subscriptions",
        json={"subscriber": "combo@example.com", "artifact_prefix": "Custom."},
    )

    ip_payload = {
        "impacted_parties": {
            "matches": [{"project": "Custom.Team", "team": None, "evidence": "match"}],
            "manual_overrides": [],
        }
    }
    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(
                affected_artifacts=["Custom.Priority"], change_payload=ip_payload
            ),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "proposed"})

    notifs = (
        await client.get("/notifications", params={"subscriber": "combo@example.com"})
    ).json()
    assert len(notifs) == 1


async def test_fan_out_no_impacted_parties_key(client):
    """Fan-out degrades gracefully when change_payload has no impacted_parties key."""
    await client.post(
        "/subscriptions",
        json={"subscriber": "watcher2@example.com", "artifact_prefix": "Custom."},
    )

    cs = (
        await client.post(
            "/change-sets",
            json=_cs_payload(affected_artifacts=[], change_payload={}),
        )
    ).json()
    resp = await client.patch(
        f"/change-sets/{cs['id']}/status", json={"status": "proposed"}
    )
    assert resp.status_code == 200

    notifs = (
        await client.get("/notifications", params={"subscriber": "watcher2@example.com"})
    ).json()
    assert notifs == []
