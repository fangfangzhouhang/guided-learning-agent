"""Learner-owned pages with foldable annotations. Never rewrite doubt history."""
from __future__ import annotations

from typing import Annotated, Literal
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import replay, skills, storage

router = APIRouter()
RowId = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
Key = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]


def install(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS doubt_pages (
            id TEXT PRIMARY KEY, student TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 1, updated REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS pages_by_student ON doubt_pages(student, updated);
        CREATE TABLE IF NOT EXISTS doubt_blocks (
            id TEXT PRIMARY KEY, page_id TEXT NOT NULL REFERENCES doubt_pages(id),
            title TEXT NOT NULL, body TEXT NOT NULL, node TEXT, source_id INTEGER
        );
        CREATE INDEX IF NOT EXISTS blocks_by_page ON doubt_blocks(page_id);
    """)


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    student: str = Field(min_length=1, max_length=40)
    op: Literal["page", "block", "delete_page", "delete_block"]
    page_id: Key | None = None
    block_id: Key | None = None
    revision: RowId | None = None
    title: str = Field(default="", max_length=80)
    body: str = Field(default="", max_length=2400)
    node_id: str | None = None
    source_id: RowId | None = None
    sources: list[RowId] = Field(default_factory=list, max_length=50)


@router.get("/api/notebook/{student}")
def snapshot(student: str):
    with storage._conn() as db:
        owner = (student.strip(),)
        pages = {r["id"]: {**r, "blocks": []} for r in db.execute(
            "SELECT id,title,body,revision FROM doubt_pages WHERE student=? ORDER BY updated DESC", owner)}
        for block in db.execute(
            """SELECT b.id,b.page_id,b.title,b.body,b.node AS node_id,b.source_id
               FROM doubt_blocks b JOIN doubt_pages p ON b.page_id=p.id
               WHERE p.student=? ORDER BY b.rowid""", owner):
            if block["page_id"] in pages:
                pages[block["page_id"]]["blocks"].append(dict(block))
        sources = [dict(r) for r in db.execute(
            """SELECT id,node AS node_id,note,reason,source,question_id,created_at
               FROM doubts WHERE student=? ORDER BY id DESC""", owner)]
        return {"pages": list(pages.values()), "sources": sources}


def _source(db, student, source_id):
    row = db.execute("SELECT node,note FROM doubts WHERE id=? AND student=?",
                     (source_id, student)).fetchone()
    if not row or row["node"] not in skills.NODES:
        raise HTTPException(404, "找不到这条疑问")
    return row


def _block(db, edit):
    if edit.op == "delete_block":
        if not db.execute("DELETE FROM doubt_blocks WHERE id=? AND page_id=?",
                          (edit.block_id, edit.page_id)).rowcount:
            raise HTTPException(404, "找不到这个条目")
        return None

    node = edit.node_id
    if edit.source_id:
        node = _source(db, edit.student, edit.source_id)["node"]
    if node is not None:
        if node not in skills.NODES:
            raise HTTPException(422, "找不到这个子点")
        # A link to a new skill must be actionable. Existing schedules stay unchanged.
        replay.ensure_card(edit.student, node)

    data = (edit.title, edit.body, node, edit.source_id)
    if edit.block_id:
        if not db.execute("""UPDATE doubt_blocks SET title=?,body=?,node=?,source_id=?
                              WHERE id=? AND page_id=?""",
                          (*data, edit.block_id, edit.page_id)).rowcount:
            raise HTTPException(404, "找不到这个条目")
        return edit.block_id
    key = uuid.uuid4().hex
    db.execute("INSERT INTO doubt_blocks VALUES (?,?,?,?,?,?)", (key, edit.page_id, *data))
    return key


@router.post("/api/notebook")
def update(edit: Edit):
    if edit.op in ("page", "block") and not edit.title:
        raise HTTPException(422, "请填写标题")
    if edit.sources and (edit.page_id or edit.op != "page"):
        raise HTTPException(422, "请在新建页面时选择疑问")
    with storage.transaction() as db:
        if edit.op == "page" and edit.page_id is None:
            key = uuid.uuid4().hex
            db.execute("INSERT INTO doubt_pages(id,student,title,body,updated) VALUES (?,?,?,?,?)",
                       (key, edit.student, edit.title, edit.body, time.time()))
            for ref in dict.fromkeys(edit.sources):
                source = _source(db, edit.student, ref)
                node = source["node"]
                title = source["note"].strip()[:80] or skills.NODES[node].title
                db.execute("INSERT INTO doubt_blocks VALUES (?,?,?,?,?,?)",
                           (uuid.uuid4().hex, key, title, "", node, ref))
            return {"page_id": key, "revision": 1}

        owner = (edit.page_id, edit.student)
        page = db.execute("SELECT revision FROM doubt_pages WHERE id=? AND student=?", owner).fetchone()
        if not page:
            raise HTTPException(404, "找不到这个页面")
        if edit.revision != page["revision"]:
            raise HTTPException(409, "页面已在别处更新，请先复制改动，再刷新页面")

        if edit.op == "delete_page":
            db.execute("DELETE FROM doubt_blocks WHERE page_id=?", (edit.page_id,))
            db.execute("DELETE FROM doubt_pages WHERE id=? AND student=?", owner)
            return {"deleted": True}
        block_id = None
        if edit.op == "page":
            db.execute("UPDATE doubt_pages SET title=?,body=? WHERE id=? AND student=?",
                       (edit.title, edit.body, *owner))
        else:
            block_id = _block(db, edit)
        db.execute("UPDATE doubt_pages SET revision=revision+1,updated=? WHERE id=? AND student=?",
                   (time.time(), *owner))
        return {"page_id": edit.page_id, "block_id": block_id, "revision": page["revision"] + 1}
