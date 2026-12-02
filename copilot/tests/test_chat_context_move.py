"""Chat in ein anderes Projekt verschieben: Notizen und Gedächtnis, die die KI darin angelegt hat, können mitkommen (ab 0.69.4)."""
from tests.conftest import DORA, as_user
from tests.test_projects import make_chat, make_project


def seed(store, project_id, chat_id):
    """Zwei Notizen und ein Gedächtnis aus dem Chat, dazu eine Datei, eine fremde Notiz und ein fremder Eintrag."""
    assert store.add_knowledge("dora", project_id, "KI-Notizen/heizung.md", "Vorlauf 35 Grad", chat_id=chat_id)
    assert store.add_knowledge("dora", project_id, "KI-Notizen/keller.md", "Keller ist trocken", chat_id=chat_id)
    assert store.add_knowledge("dora", project_id, "plan.pdf", "Plan", data=b"%PDF", mime="application/pdf", origin="ai", chat_id=chat_id)
    assert store.add_knowledge("dora", project_id, "hochgeladen.md", "von Hand")
    assert store.project_memory_save("dora", project_id, "Vorlauf", "35 Grad", "dora", "said", chat_id=chat_id)
    assert store.project_memory_save("dora", project_id, "Fremd", "anderer Chat", "dora", "said", chat_id="anderer")


def names(store, project_id):
    return sorted(e["name"] for e in store.list_knowledge("dora", project_id))


def topics(store, project_id):
    return sorted(m["topic"] for m in store.project_memory_list("dora", project_id))


def test_chat_context_lists_only_own_text_notes(client, store):
    old, new = make_project(client, "Alt"), make_project(client, "Neu")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    r = client.get(f"/api/chats/{chat['id']}/context", headers=as_user(DORA))
    assert r.status_code == 200
    assert r.json() == {"notes": ["KI-Notizen/heizung.md", "KI-Notizen/keller.md"], "memories": ["Vorlauf"]}
    # Chat ohne Projekt oder ohne eigene Einträge: nichts zu fragen
    loose = make_chat(client)
    assert client.get(f"/api/chats/{loose['id']}/context", headers=as_user(DORA)).json() == {"notes": [], "memories": []}
    assert client.get("/api/chats/gibtsnicht/context", headers=as_user(DORA)).status_code == 404


def test_move_takes_notes_along(client, store):
    old, new = make_project(client, "Alt"), make_project(client, "Neu")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    r = client.patch(f"/api/chats/{chat['id']}", json={"project_id": new["id"], "take_context": "move"}, headers=as_user(DORA, True))
    assert r.status_code == 200 and r.json()["project_id"] == new["id"]
    assert names(store, new["id"]) == ["KI-Notizen/heizung.md", "KI-Notizen/keller.md"]
    assert names(store, old["id"]) == ["hochgeladen.md", "plan.pdf"]  # Datei und Hochgeladenes bleiben
    assert topics(store, new["id"]) == ["Vorlauf"] and topics(store, old["id"]) == ["Fremd"]
    # die Notizen merken sich ihren Chat auch im neuen Projekt
    assert client.get(f"/api/chats/{chat['id']}/context", headers=as_user(DORA)).json()["memories"] == ["Vorlauf"]


def test_move_copy_keeps_originals(client, store):
    old, new = make_project(client, "Alt"), make_project(client, "Neu")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    client.patch(f"/api/chats/{chat['id']}", json={"project_id": new["id"], "take_context": "copy"}, headers=as_user(DORA, True))
    assert names(store, new["id"]) == ["KI-Notizen/heizung.md", "KI-Notizen/keller.md"]
    assert "KI-Notizen/heizung.md" in names(store, old["id"]) and topics(store, old["id"]) == ["Fremd", "Vorlauf"]
    assert store.knowledge_texts("dora", new["id"]) == [("KI-Notizen/heizung.md", "Vorlauf 35 Grad"), ("KI-Notizen/keller.md", "Keller ist trocken")]


def test_move_without_take_leaves_everything(client, store):
    old, new = make_project(client, "Alt"), make_project(client, "Neu")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    client.patch(f"/api/chats/{chat['id']}", json={"project_id": new["id"]}, headers=as_user(DORA, True))
    assert names(store, new["id"]) == [] and topics(store, new["id"]) == []
    assert len(names(store, old["id"])) == 4


def test_move_keeps_existing_entries_of_target(client, store):
    old, new = make_project(client, "Alt"), make_project(client, "Neu")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    store.add_knowledge("dora", new["id"], "KI-Notizen/heizung.md", "schon da")
    store.project_memory_save("dora", new["id"], "vorlauf", "schon da", "dora", "said")
    client.patch(f"/api/chats/{chat['id']}", json={"project_id": new["id"], "take_context": "move"}, headers=as_user(DORA, True))
    assert names(store, new["id"]) == ["KI-Notizen/heizung (2).md", "KI-Notizen/heizung.md", "KI-Notizen/keller.md"]
    assert store.knowledge_texts("dora", new["id"])[1] == ("KI-Notizen/heizung.md", "schon da")
    assert topics(store, new["id"]) == ["Vorlauf (2)", "vorlauf"]


def test_take_context_ignored_without_source_or_target(client, store):
    old = make_project(client, "Alt")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    # aus dem Projekt herausnehmen: nichts wird mitgenommen, nichts geht verloren
    r = client.patch(f"/api/chats/{chat['id']}", json={"project_id": None, "take_context": "move"}, headers=as_user(DORA, True))
    assert r.status_code == 200 and len(names(store, old["id"])) == 4
    r = client.patch(f"/api/chats/{chat['id']}", json={"take_context": "dazu"}, headers=as_user(DORA, True))
    assert r.status_code == 422


def test_other_person_cannot_take_context(client, store):
    old, new = make_project(client, "Alt"), make_project(client, "Neu")
    chat = make_chat(client, project_id=old["id"])
    seed(store, old["id"], chat["id"])
    assert store.take_chat_context("adm01", chat["id"], old["id"], new["id"], "move") == {"notes": 0, "memories": 0}
    assert names(store, new["id"]) == []


def test_ai_tools_record_the_chat(store):
    """knowledge_save und memory_save der KI tragen den Chat ein, aus dem sie kommen."""
    import asyncio

    from app.context_tools import ContextToolbox

    project = store.create_project("dora", "Haus")
    chat = store.create_chat("dora")
    store.move_chat("dora", chat["id"], project["id"])
    counter = iter(range(1, 100))

    async def ask(*_):
        return "allow"

    box = ContextToolbox(
        store, "dora", "Dora", project_id=project["id"], chat_id=chat["id"], memory_enabled=True, household_write=True,
        force_confirm=False, ask=ask, record=lambda e: None, next_id=lambda: next(counter),
    )
    asyncio.run(box.knowledge_save({"name": "heizung", "content": "Vorlauf 35 Grad"}))
    asyncio.run(box.memory_save({"scope": "project", "topic": "Vorlauf", "content": "35 Grad"}))
    found = store.chat_context("dora", chat["id"])
    assert [n["name"] for n in found["notes"]] == ["KI/heizung.md"]
    assert [m["topic"] for m in found["memories"]] == ["Vorlauf"]

def test_migration_adds_origin_chat(tmp_path):
    from app.db import SCHEMA_VERSION, Store

    path = tmp_path / "v39.sqlite3"
    store = Store(path)
    store._conn.execute("ALTER TABLE knowledge DROP COLUMN chat_id")
    store._conn.execute("ALTER TABLE project_memories DROP COLUMN chat_id")
    store._conn.execute("PRAGMA user_version = 39")
    store._conn.commit()
    store.close()
    store = Store(path)
    try:
        for table in ("knowledge", "project_memories"):
            assert "chat_id" in {r["name"] for r in store._conn.execute(f"PRAGMA table_info({table})")}
        assert store._conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    finally:
        store.close()
