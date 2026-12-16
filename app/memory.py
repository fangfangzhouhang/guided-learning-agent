"""Structured teaching preferences and bounded, user-scoped conversation context."""
from __future__ import annotations

import json
import re
import time
import unicodedata

from . import storage

FIELDS = {
    "nickname": ("称呼", ()),
    "style": ("讲解顺序", ("例题优先", "图解优先", "公式优先", "类比优先")),
    "detail": ("回答长度", ("简短", "详细")),
    "pace": ("互动节奏", ("一步一问", "先给全貌")),
    "goal": ("学习目标", ("备考", "理解原理", "动手实践", "查漏补缺")),
    "duration": ("每次学习", tuple(f"{n} 分钟" for n in (5, 10, 15, 20, 25, 30, 45, 60))),
}


def install(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS assistant_state(
            student TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1,
            conversation INTEGER NOT NULL DEFAULT 0, generation INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS teaching_preferences(
            student TEXT, field TEXT, value TEXT NOT NULL, source TEXT NOT NULL,
            updated_at REAL NOT NULL, PRIMARY KEY(student,field)
        );
        CREATE TABLE IF NOT EXISTS assistant_turns(
            id INTEGER PRIMARY KEY, student TEXT NOT NULL, conversation INTEGER NOT NULL,
            generation INTEGER NOT NULL, question TEXT NOT NULL, response TEXT NOT NULL,
            node TEXT, intent TEXT NOT NULL, created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS assistant_by_student ON assistant_turns(student,conversation,id);
    """)
    # Switching conversations invalidates in-flight calls without reviving
    # prompts written before a preference was forgotten or paused.
    if "selection" not in {r["name"] for r in db.execute("PRAGMA table_info(assistant_state)")}:
        db.execute("ALTER TABLE assistant_state ADD COLUMN selection INTEGER NOT NULL DEFAULT 0")
    from . import library
    library.install(db)


def state(db, student):
    row = db.execute("SELECT * FROM assistant_state WHERE student=?", (student,)).fetchone()
    return dict(row) if row else {"enabled": 1, "conversation": 0, "generation": 0, "selection": 0}


def snapshot(student):
    with storage._conn() as db:
        settings = state(db, student)
        prefs = {r["field"]: r for r in db.execute(
            "SELECT * FROM teaching_preferences WHERE student=?", (student,))}
        count = db.execute("SELECT COUNT(DISTINCT node) FROM doubts WHERE student=?", (student,)).fetchone()[0]
    fields = []
    for key, (label, options) in FIELDS.items():
        item = prefs.get(key)
        fields.append({"key": key, "label": label, "options": options,
                       "value": item["value"] if item else "", "source": item["source"] if item else "",
                       "updated_at": item["updated_at"] if item else None})
    return {"enabled": bool(settings["enabled"]), "fields": fields, "doubt_count": count}


def _validate(key, value):
    if key not in FIELDS:
        raise ValueError("没有这项偏好")
    if key == "nickname":
        if not re.fullmatch(r"[A-Za-z0-9\u4e00-\u9fff]{2,12}", value) or re.search(r"\d{6}", value):
            raise ValueError("称呼请用 2 至 12 个中英文字或数字，不填写联系方式")
    elif value not in FIELDS[key][1]:
        raise ValueError("请选择列表中的偏好")


def select_conversation(db, student, target=None):
    """Allocate after the newest turn, even if the learner just reopened an older chat."""
    db.execute("INSERT OR IGNORE INTO assistant_state(student) VALUES (?)", (student,))
    if target is None:
        newest = db.execute("SELECT MAX(conversation) FROM assistant_turns WHERE student=?", (student,)).fetchone()[0]
        target = max(newest or 0, state(db, student)["conversation"]) + 1
    db.execute("UPDATE assistant_state SET conversation=?, selection=selection+1 WHERE student=?",
               (target, student))


def change(student, op, key="", value="", *, source="面板"):
    """Change only preferences or the active conversation. Never reset learning evidence."""
    if not student.strip():
        raise ValueError("请选择学生")
    with storage.transaction() as db:
        db.execute("INSERT OR IGNORE INTO assistant_state(student) VALUES (?)", (student,))
        if op == "new":
            select_conversation(db, student)
            return snapshot(student)
        elif op in ("resume", "pause"):
            db.execute("UPDATE assistant_state SET enabled=? WHERE student=?", (int(op == "resume"), student))
        elif op == "clear":
            db.execute("DELETE FROM teaching_preferences WHERE student=?", (student,))
        elif op == "forget" and key in FIELDS:
            db.execute("DELETE FROM teaching_preferences WHERE student=? AND field=?", (student, key))
        elif op == "set":
            if not state(db, student)["enabled"]:
                raise ValueError("请先恢复偏好记忆")
            _validate(key, value)
            db.execute("""INSERT INTO teaching_preferences VALUES (?,?,?,?,?)
                          ON CONFLICT(student,field) DO UPDATE SET value=excluded.value,
                          source=excluded.source,updated_at=excluded.updated_at""",
                       (student, key, value, source, time.time()))
        else:
            raise ValueError("未知的记忆操作")
        # Old claims and replies cannot put a forgotten value back into the prompt.
        db.execute("UPDATE assistant_state SET generation=generation+1 WHERE student=?", (student,))
        return snapshot(student)


_STYLE = (("例题优先", r"例题|例子|举例|案例"), ("图解优先", r"看图|画图|图解|图示|电路图"),
          ("公式优先", r"公式|推导"), ("类比优先", r"类比|比喻|打比方"))
_PATTERNS = {
    "style": _STYLE,
    "detail": (("简短", r"简短|短一点|短点|精简|简洁|少说"), ("详细", r"详细|细一点|展开讲")),
    "pace": (("一步一问", r"一步一问|一步一步|一次一[个步]|慢一点|慢点"),
             ("先给全貌", r"先.{0,3}(?:全貌|框架|整体|大纲)")),
    "goal": (("备考", r"备考|准备考试|期末考试"), ("理解原理", r"理解原理|弄懂原理"),
             ("动手实践", r"动手实践|做实验|做项目"), ("查漏补缺", "查漏补缺")),
}
_FORGET = {"nickname": "名字|称呼|昵称", "style": "顺序|风格|讲法|图解|例题|公式|类比",
           "duration": "时长|时间", "detail": "长短|长度|详略|简短|详细", "pace": "节奏", "goal": "目标"}
_MINUTES = {"五": 5, "十": 10, "十五": 15, "二十": 20, "二十五": 25,
            "三十": 30, "四十五": 45, "六十": 60}


def extract(message):
    """Parse first-person preference statements only. No model-authored memory."""
    text = unicodedata.normalize("NFKC", message).strip()
    if len(text) > 180 or re.search(r"别记|不要记|不用记|不记录|仅这次|今天|这一次|这次|暂时|假如|如果|[?？]|吗[呀呢。!]*$", text):
        return []
    if re.match(r"^(?:请)?(?:忘掉|忘记|删除|清除)", text):
        keys = [k for k, pat in _FORGET.items() if re.search(pat, text)]
        return [("forget", keys[0], "")] if len(keys) == 1 else []
    if not re.search(r"^(?:请|老师[，,、 ]*)?(?:帮我)?(?:记住|记一下|以后|今后|下次都|我(?:更|比较|最)?(?:喜欢|习惯|偏好|希望|每次)|每次|叫我|称呼我)", text):
        return []
    if re.search(r"不想|不要|不爱|不喜欢|不习惯|讨厌|不再|别用|别叫|不希望", text):
        return []
    values = {}
    name = re.search(r"(?:称呼我|叫我)([a-zA-Z0-9\u4e00-\u9fff]{2,12})(?=[,。.!、\s]|$)", text)
    if name and not re.search(r"给|讲|举例|以后|[0-9]{6}|学习|回答", name[1]):
        values["nickname"] = name[1]
    for field, patterns in _PATTERNS.items():
        hits = [(hit.start(), value) for value, pattern in patterns if (hit := re.search(pattern, text))]
        if hits:
            values[field] = min(hits)[1]
    duration = re.search(r"(?<!\d)(\d{1,3}|[一二三四五六十]{1,3})\s*分钟", text)
    if duration:
        label = f"{_MINUTES.get(duration[1], duration[1])} 分钟"
        if label in FIELDS["duration"][1]:
            values["duration"] = label
    return [("set", k, v) for k, v in values.items()]


def apply_statement(student, message):
    edits = extract(message)
    changes = []
    for op, key, value in edits:
        change(student, op, key, value, source="对话")
        changes.append("已记住 · " + value if op == "set" else "已忘记 · " + FIELDS[key][0])
    return changes


def recent(student, *, visible=False):
    with storage._conn() as db:
        s = state(db, student)
        if not visible and not s["enabled"]:
            return []
        sql = "SELECT * FROM assistant_turns WHERE student=? AND conversation=?"
        args = [student, s["conversation"]]
        if not visible:
            sql += " AND generation=?"
            args.append(s["generation"])
        rows = db.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, 25 if visible else 6)).fetchall()
    return [{**dict(r), "response": json.loads(r["response"])} for r in reversed(rows)]


def transcript(student):
    result = []
    for turn in recent(student, visible=True):
        answer = turn["response"]
        result.append({"role": "user", "content": turn["question"]})
        result.append({**answer, "role": "assistant", "content": answer["reply"]})
    return result


def record(student, s, question, out, topic):
    with storage.transaction() as db:
        active = state(db, student)
        if any(active[key] != s[key] for key in ("generation", "selection", "conversation")):
            return False
        public = {k: v for k, v in out.items() if k not in ("memory_changes", "test_assisted", "recalled_note")}
        db.execute("""INSERT INTO assistant_turns(student,conversation,generation,question,response,node,intent,created_at)
                      VALUES (?,?,?,?,?,?,?,?)""",
                   (student, s["conversation"], s["generation"], question,
                    json.dumps(public, ensure_ascii=False), topic, out["intent"], time.time()))
        return True
