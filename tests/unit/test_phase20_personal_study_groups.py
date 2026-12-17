"""Unit & security tests for Personal-Account native Study Groups (no workspace switching)."""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from acadmess.auth.policy import AccessPolicy
from acadmess.db.models import (
    StudyGroup,
    StudyGroupInvite,
    StudyGroupItem,
    StudyGroupJoinRequest,
    StudyGroupMember,
)
from tests.unit.test_phase16_security_and_storage import _build_phase16_env, _pdf_bytes


def _patch_personal_groups_session(container, state) -> None:
    """Extend test_phase16's fake session with StudyGroup* tables."""
    orig_provider = container.session_provider
    state.setdefault("study_groups", [])
    state.setdefault("study_group_members", [])
    state.setdefault("study_group_items", [])
    state.setdefault("study_group_invites", [])
    state.setdefault("study_group_join_requests", [])

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return list(self._rows)

    class _FakeExec:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return list(self._rows)

    @contextmanager
    def _wrapped():
        with orig_provider() as sess:
            orig_add = sess.add
            orig_scalar = sess.scalar
            orig_scalars = sess.scalars
            orig_execute = sess.execute
            orig_delete = sess.delete

            def _link_groups():
                for g in state["study_groups"]:
                    g.members = [m for m in state["study_group_members"] if m.group_id == g.id]
                for it in state["study_group_items"]:
                    it.subject = next(
                        (s for s in state["subjects"] if s.id == it.subject_id), None
                    )
                    it.document = next(
                        (d for d in state["docs"] if d.id == it.document_id), None
                    )
                    it.shared_by = next(
                        (u for u in state["users"] if u.id == it.shared_by_user_id), None
                    )

            def _add(obj):
                _link_groups()
                if isinstance(obj, StudyGroup):
                    if obj.id is None:
                        obj.id = uuid.uuid4()
                    state["study_groups"].append(obj)
                    return
                if isinstance(obj, StudyGroupMember):
                    if obj.id is None:
                        obj.id = uuid.uuid4()
                    state["study_group_members"].append(obj)
                    return
                if isinstance(obj, StudyGroupItem):
                    if obj.id is None:
                        obj.id = uuid.uuid4()
                    state["study_group_items"].append(obj)
                    return
                if isinstance(obj, StudyGroupInvite):
                    if obj.id is None:
                        obj.id = uuid.uuid4()
                    state["study_group_invites"].append(obj)
                    return
                if isinstance(obj, StudyGroupJoinRequest):
                    if obj.id is None:
                        obj.id = uuid.uuid4()
                    state["study_group_join_requests"].append(obj)
                    return
                orig_add(obj)

            def _scalar(stmt):
                _link_groups()
                sql = str(stmt)
                vals = sess._flat(stmt.compile().params)
                if "FROM study_groups" in sql:
                    return next(
                        (g for g in state["study_groups"] if g.id in vals or g.slug in vals),
                        None,
                    )
                if "FROM study_group_members" in sql:
                    return next(
                        (
                            m
                            for m in state["study_group_members"]
                            if m.group_id in vals and m.user_id in vals
                        ),
                        None,
                    )
                if "FROM study_group_invites" in sql:
                    return next(
                        (i for i in state["study_group_invites"] if i.code in vals),
                        None,
                    )
                if "FROM study_group_join_requests" in sql:
                    return next(
                        (
                            r
                            for r in state["study_group_join_requests"]
                            if (r.id in vals) or (r.group_id in vals and r.user_id in vals)
                        ),
                        None,
                    )
                if "FROM study_group_items JOIN study_group_members" in sql:
                    doc_id = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                    uid = [v for v in vals if isinstance(v, uuid.UUID)][-1] if vals else None
                    my_g = {
                        m.group_id for m in state["study_group_members"] if m.user_id == uid
                    }
                    return next(
                        (
                            it
                            for it in state["study_group_items"]
                            if it.document_id == doc_id and it.group_id in my_g and it.is_approved
                        ),
                        None,
                    )
                if "FROM study_group_items" in sql:
                    return next(
                        (
                            it
                            for it in state["study_group_items"]
                            if (it.id in vals) or (it.group_id in vals and it.document_id in vals)
                        ),
                        None,
                    )
                return orig_scalar(stmt)

            def _scalars(stmt):
                _link_groups()
                sql = str(stmt)
                vals = sess._flat(stmt.compile().params)
                if "FROM study_groups" in sql:
                    rows = [g for g in state["study_groups"] if g.is_active]
                    if "study_groups.owner_user_id =" in sql:
                        rows = [g for g in rows if g.owner_user_id in vals]
                    if "study_groups.is_discoverable IS true" in sql:
                        rows = [g for g in rows if g.is_discoverable]
                    return _FakeScalars(rows)
                if "FROM study_group_invites" in sql:
                    rows = [
                        i
                        for i in state["study_group_invites"]
                        if i.group_id in vals and i.is_active
                    ]
                    rows.sort(
                        key=lambda x: getattr(x, "created_at", None)
                        or datetime.min.replace(tzinfo=UTC),
                        reverse=True,
                    )
                    return _FakeScalars(rows)
                if "FROM study_group_members" in sql:
                    return _FakeScalars(
                        [m for m in state["study_group_members"] if m.group_id in vals]
                    )
                if "FROM study_group_items JOIN study_group_members" in sql:
                    uid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                    my_g = {
                        m.group_id for m in state["study_group_members"] if m.user_id == uid
                    }
                    return _FakeScalars(
                        [
                            it
                            for it in state["study_group_items"]
                            if it.group_id in my_g and it.is_approved
                        ]
                    )
                if "FROM study_group_items" in sql:
                    rows = [it for it in state["study_group_items"] if it.group_id in vals]
                    if "study_group_items.is_approved IS true" in sql:
                        rows = [it for it in rows if it.is_approved]
                    return _FakeScalars(rows)
                if "FROM study_group_join_requests" in sql:
                    return _FakeScalars(
                        [
                            r
                            for r in state["study_group_join_requests"]
                            if r.user_id in vals and r.status == "pending"
                        ]
                    )
                if "SELECT documents.id \nFROM" in sql or "SELECT documents.id FROM" in sql:
                    return _FakeScalars(
                        [d.id for d in state["docs"] if d.subject_id in vals]
                    )
                if "FROM documents" in sql and "documents.subject_id IN" in sql:
                    return _FakeScalars([d for d in state["docs"] if d.subject_id in vals])
                if "FROM documents" in sql and (
                    "documents.id IN" in sql or "documents.id =" in sql
                ):
                    return _FakeScalars(
                        [d for d in state["docs"] if d.id in vals]
                    )
                return orig_scalars(stmt)

            def _execute(stmt):
                _link_groups()
                sql = str(stmt)
                vals = sess._flat(stmt.compile().params)
                if "FROM study_groups JOIN study_group_members" in sql:
                    uid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                    pairs = []
                    for m in state["study_group_members"]:
                        if m.user_id == uid:
                            g = next(
                                (
                                    grp
                                    for grp in state["study_groups"]
                                    if grp.id == m.group_id and grp.is_active
                                ),
                                None,
                            )
                            if g is not None:
                                pairs.append((g, m))
                    return _FakeExec(pairs)
                if "FROM study_group_members JOIN users" in sql:
                    gid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                    pairs = []
                    for m in state["study_group_members"]:
                        if m.group_id == gid:
                            u = next((usr for usr in state["users"] if usr.id == m.user_id), None)
                            if u is not None:
                                pairs.append((m, u))
                    return _FakeExec(pairs)
                if "FROM study_group_join_requests JOIN users" in sql:
                    gid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                    pairs = []
                    for r in state["study_group_join_requests"]:
                        if r.group_id == gid and r.status == "pending":
                            u = next((usr for usr in state["users"] if usr.id == r.user_id), None)
                            if u is not None:
                                pairs.append((r, u))
                    return _FakeExec(pairs)
                return orig_execute(stmt)

            def _delete(obj):
                if isinstance(obj, StudyGroupMember):
                    state["study_group_members"] = [
                        m for m in state["study_group_members"] if m is not obj
                    ]
                    return
                if isinstance(obj, StudyGroupItem):
                    state["study_group_items"] = [
                        it for it in state["study_group_items"] if it is not obj
                    ]
                    return
                orig_delete(obj)

            sess.add = _add
            sess.scalar = _scalar
            sess.scalars = _scalars
            sess.execute = _execute
            sess.delete = _delete
            yield sess

    container.session_provider = _wrapped


def test_personal_groups_no_workspace_switching_24h_codes_and_search(tmp_path: Path) -> None:
    app, container, state = _build_phase16_env(tmp_path)
    _patch_personal_groups_session(container, state)
    leader = TestClient(app)
    alice = TestClient(app)
    bob = TestClient(app)

    leader.post(
        "/signup",
        data={"full_name": "Leader", "email": "lead@example.com", "password": "password123"},
        follow_redirects=False,
    )
    alice.post(
        "/signup",
        data={"full_name": "Alice", "email": "alice@example.com", "password": "password123"},
        follow_redirects=False,
    )
    bob.post(
        "/signup",
        data={"full_name": "Bob", "email": "bob@example.com", "password": "password123"},
        follow_redirects=False,
    )

    # Create up to 3 groups; 4th fails
    g_ids: list[str] = []
    for idx in range(1, 4):
        r = leader.post(
            "/api/groups",
            json={"name": f"CSET Group {idx}", "is_public": (idx == 1), "is_discoverable": True},
        )
        assert r.status_code == 201
        g_ids.append(r.json()["id"])
    assert leader.post("/api/groups", json={"name": "Group 4"}).status_code == 400

    # Groups NEVER appear in workspace switcher (Personal remains the only workspace)
    ws_list = leader.get("/api/workspaces").json()
    assert len(ws_list) == 1
    assert ws_list[0]["kind"] == "personal"

    # Search by name + public direct join + private request/approve
    found = alice.get("/api/groups/search?q=Group 1").json()
    assert [g["name"] for g in found] == ["CSET Group 1"]
    assert alice.post(f"/api/groups/{g_ids[0]}/join-public").status_code == 200
    assert alice.post(f"/api/groups/{g_ids[1]}/join-public").status_code == 400

    req = alice.post(f"/api/groups/{g_ids[1]}/join-requests", json={"message": "Add me"})
    assert req.status_code == 201
    req_id = req.json()["id"]
    assert (
        leader.post(f"/api/groups/{g_ids[1]}/join-requests/{req_id}/review?approve=true").status_code
        == 200
    )

    # Any member can share 24h code; /join redirects directly to /ui/groups/{id}
    code1 = alice.get(f"/api/groups/{g_ids[1]}/invite").json()["code"]
    assert code1.startswith("GRP-")
    assert alice.post(f"/api/groups/{g_ids[1]}/invite/refresh").status_code == 403

    join_page = bob.get(f"/join?code={code1}")
    assert join_page.status_code == 200
    assert "Join &amp; Open CSET Group 2" in join_page.text
    join_sub = bob.post("/join", data={"code": code1}, follow_redirects=False)
    assert join_sub.status_code == 303
    assert join_sub.headers["location"] == f"/ui/groups/{g_ids[1]}"

    # Expired code fails and auto-rotates
    inv_row = next(i for i in state["study_group_invites"] if i.code == code1)
    inv_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    assert bob.post("/api/groups/join-code", json={"code": code1}).status_code == 400
    code2 = alice.get(f"/api/groups/{g_ids[1]}/invite").json()["code"]
    assert code2 != code1

    # Group page has NO direct upload button, only Add from Personal Library
    grp_html = alice.get(f"/ui/groups/{g_ids[1]}").text
    assert "Add from Personal Library" in grp_html
    assert "openUploadModal()" not in grp_html
    assert 'class="group-detail-layout"' in grp_html
    assert 'id="group-members-modal"' in grp_html
    assert "group-materials-card" in grp_html
    assert "<table" not in grp_html
    assert "@media (max-width: 700px)" in grp_html
    assert "Only the selected documents will be shared." in grp_html

    bob_user = next(user for user in state["users"] if user.email == "bob@example.com")
    leader_detail_html = leader.get(f"/ui/groups/{g_ids[1]}").text
    assert f"removeMember('{g_ids[1]}', '{bob_user.id}')" in leader_detail_html
    assert f"removeMember('{g_ids[1]}', '{bob_user.id}')" not in grp_html

    directory = leader.get("/ui/groups")
    assert directory.status_code == 200
    assert "Groups created" in directory.text
    assert "Discover Groups" in directory.text
    assert "Your Groups" in directory.text
    assert 'class="card group-directory-card"' in directory.text
    assert " / 3" in directory.text

    assert alice.delete(f"/api/groups/{g_ids[1]}/members/{bob_user.id}").status_code == 403
    assert leader.delete(f"/api/groups/{g_ids[1]}/members/{bob_user.id}").status_code == 204


def test_personal_item_sharing_partial_subject_privacy_and_approvals(tmp_path: Path) -> None:
    app, container, state = _build_phase16_env(tmp_path)
    _patch_personal_groups_session(container, state)
    leader = TestClient(app)
    alice = TestClient(app)
    bob = TestClient(app)

    leader.post(
        "/signup",
        data={"full_name": "Leader", "email": "lead2@example.com", "password": "password123"},
        follow_redirects=False,
    )
    alice.post(
        "/signup",
        data={"full_name": "Alice", "email": "alice2@example.com", "password": "password123"},
        follow_redirects=False,
    )
    bob.post(
        "/signup",
        data={"full_name": "Bob", "email": "bob2@example.com", "password": "password123"},
        follow_redirects=False,
    )

    # Alice uploads 2 files to CSET334 in her Personal Workspace
    s_up = alice.post("/api/subjects", json={"code": "CSET334", "name": "App AI"})
    assert s_up.status_code == 201
    up1 = alice.post(
        "/api/documents/upload",
        data={"subject_code": "CSET334", "doc_type": "notes", "is_published": "true"},
        files={"file": ("shared_lec.pdf", _pdf_bytes("Shared lecture"), "application/pdf")},
    )
    up2 = alice.post(
        "/api/documents/upload",
        data={"subject_code": "CSET334", "doc_type": "notes", "is_published": "true"},
        files={"file": ("private_notes.pdf", _pdf_bytes("Private notes"), "application/pdf")},
    )
    shared_doc_id = uuid.UUID(up1.json()["document_id"])
    private_doc_id = uuid.UUID(up2.json()["document_id"])

    # Leader creates group requiring approval
    grp = leader.post(
        "/api/groups",
        json={"name": "AI Exam Prep", "is_public": True, "require_publish_approval": True},
    ).json()
    gid = grp["id"]
    assert alice.post(f"/api/groups/{gid}/join-public").status_code == 200
    assert bob.post(f"/api/groups/{gid}/join-public").status_code == 200

    # Alice shares ONLY shared_lec.pdf (1 of 2 files in CSET334)
    add_res = alice.post(
        f"/api/groups/{gid}/items",
        json={"document_ids": [str(shared_doc_id)]},
    )
    assert add_res.status_code == 201, add_res.text
    item_id = add_res.json()[0]["id"]
    assert add_res.json()[0]["is_approved"] is False

    alice_group_html = alice.get(f"/ui/groups/{gid}").text
    bob_group_html = bob.get(f"/ui/groups/{gid}").text
    leader_group_html = leader.get(f"/ui/groups/{gid}").text
    assert "Pending approval" in alice_group_html
    assert "Pending approval</span>" not in bob_group_html
    assert f"approveGroupItem('{gid}', '{item_id}')" in leader_group_html
    assert "group-requests-title" not in bob_group_html

    # Before approval, Bob does NOT get shared_doc_id in Personal+Group AccessScope
    alice_subj_id = uuid.UUID(s_up.json()["id"])
    bob_user = next(u for u in state["users"] if u.email == "bob2@example.com")
    with container.session_provider() as session:
        scope_before = AccessPolicy.resolve_scope_for_user(session, bob_user.id)
        assert not (
            scope_before.allows_subject(alice_subj_id)
            and scope_before.allows_document(shared_doc_id)
        )

    # Leader approves -> Bob can now inspect & search shared_doc_id, NEVER private_doc_id
    assert alice.post(f"/api/groups/{gid}/items/{item_id}/approve").status_code == 403
    assert leader.post(f"/api/groups/{gid}/items/{item_id}/approve").status_code == 200
    assert bob.get(f"/ui/documents/{shared_doc_id}").status_code == 200

    with container.session_provider() as session:
        scope_after = AccessPolicy.resolve_scope_for_user(session, bob_user.id)
        assert scope_after.allows_subject(alice_subj_id)
        assert scope_after.allows_document(shared_doc_id)
        assert not scope_after.allows_document(private_doc_id)

    # Multiple subjects render as separate sections and keep approval controls leader-only.
    second_subject = alice.post(
        "/api/subjects", json={"code": "CSET415", "name": "AUTOMATA"}
    )
    assert second_subject.status_code == 201
    second_upload = alice.post(
        "/api/documents/upload",
        data={"subject_code": "CSET415", "doc_type": "slides", "is_published": "true"},
        files={"file": ("automata.pdf", _pdf_bytes("Automata lecture"), "application/pdf")},
    )
    second_doc_id = uuid.UUID(second_upload.json()["document_id"])
    second_share = alice.post(
        f"/api/groups/{gid}/items", json={"document_ids": [str(second_doc_id)]}
    )
    assert second_share.status_code == 201, second_share.text
    second_item_id = second_share.json()[0]["id"]
    assert leader.post(f"/api/groups/{gid}/items/{second_item_id}/approve").status_code == 200
    detail_with_two_subjects = leader.get(f"/ui/groups/{gid}").text
    assert detail_with_two_subjects.count('class="group-subject-block"') == 2
    assert "CSET334 — App AI" in detail_with_two_subjects
    assert "CSET415 — AUTOMATA" in detail_with_two_subjects

    # Bob cannot remove Alice's item, Alice can remove her own (and her personal file stays)
    assert bob.delete(f"/api/groups/{gid}/items/{item_id}").status_code == 403
    assert alice.delete(f"/api/groups/{gid}/items/{item_id}").status_code == 204
    assert alice.get(f"/api/documents/{shared_doc_id}").status_code == 200

    # Selecting a whole subject may include its checked child files in the
    # same request. The service must share each ready file only once.
    subject_res = alice.post(
        f"/api/groups/{gid}/items",
        json={
            "subject_ids": [str(alice_subj_id)],
            "document_ids": [str(shared_doc_id), str(private_doc_id)],
        },
    )
    assert subject_res.status_code == 201, subject_res.text
    assert {item["document_id"] for item in subject_res.json()} == {
        str(shared_doc_id),
        str(private_doc_id),
    }
    assert len(subject_res.json()) == 2
