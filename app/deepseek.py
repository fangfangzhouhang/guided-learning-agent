"""Process-local DeepSeek teacher. No dotenv, credential persistence or automatic retries."""
import httpx

from . import chat_timing

MODEL = "deepseek-flash"
ENDPOINT = "https://api.deepseek.com/chat/completions"


@chat_timing.measure("deepseek")
def complete(key, messages, *, limit=600):
    try:
        response = httpx.post(
            ENDPOINT,
            headers={"Authorization": "Bearer " + key},
            json={"model": MODEL, "messages": messages, "stream": False,
                  "thinking": {"type": "disabled"}, "max_tokens": limit},
            follow_redirects=False, timeout=45,
        )
        if response.status_code != 200:
            return None, "HTTP " + str(response.status_code)
        text = response.json()["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            return None, "空响应"
        return text.strip(), "成功"
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, UnicodeError):
        return None, "连接或响应异常"


def probe(key):
    # One illustrative question, with a fixed public course excerpt. No student data.
    from . import knowledge
    source = knowledge.get_concept("q_point")["summary"]
    return complete(key, [
        {"role": "system", "content": "仅根据课程资料[1]给一句思考提示，标注[1]，不要给答案。资料[1] " + source},
        {"role": "user", "content": "为什么分压偏置电路中的 Re 能稳定工作点？"},
    ], limit=150)
