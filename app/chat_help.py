"""Non-instructional questions only. The browser reads the same closed set."""
import json
from pathlib import Path
import re
import unicodedata

_PATH = Path(__file__).resolve().parents[1] / "static" / "chat-help.json"
_TOPICS = [(re.compile(item["match"]), item) for item in json.loads(_PATH.read_text(encoding="utf8"))]


def match(text):
    if len(text) > 80:
        return None
    value = unicodedata.normalize("NFKC", text).lower()
    value = value.replace("您", "你")
    value = re.sub(r"[\s,。.!?、~…:;]+", "", value)
    short = re.sub(r"^(?:老师)?(?:(?:你好|哈喽|嗨|hello|hi)[呀啊]?)?(?:老师)?(?:请问(?:一下)?|麻烦问一下)?", "", value)
    for phrase in (value, short):
        for pattern, item in _TOPICS:
            if pattern.fullmatch(phrase) or pattern.fullmatch(phrase.rstrip("呀啊呢嘛啦哦哇")):
                return item
    return None


def course_history(messages):
    """Keep the previous subject available even after an interruption like 谢谢."""
    result = []
    skip_answer = False
    for message in messages:
        if message["role"] == "user":
            skip_answer = match(message["content"]) is not None
        if not skip_answer:
            result.append(message)
    return result
