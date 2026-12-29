"""One small client for any AI service with an OpenAI-style API."""
import json

from .config import Problem
from .http import request


def ready(settings):
    return bool(settings.get("LLM_API_KEY") and settings.get("LLM_MODEL"))


def ask(settings, system, user, timeout=120):
    answer = request("POST", f"{settings.get('LLM_BASE_URL').rstrip('/')}/chat/completions", {
        "model": settings.need("LLM_MODEL"),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }, {"Authorization": f"Bearer {settings.need('LLM_API_KEY')}"}, timeout=timeout)
    try:
        return answer["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        raise Problem("The AI returned no text.") from None


def ask_json(settings, system, user, kind=dict):
    """Asks for JSON and accepts it even when the AI writes a few words around it."""
    text = ask(settings, system, user)
    first, last = ("{", "}") if kind is dict else ("[", "]")
    try:
        value = json.loads(text[text.index(first):text.rindex(last) + 1])
    except ValueError:
        raise Problem("The AI did not return the format we asked for.") from None
    if not isinstance(value, kind):
        raise Problem("The AI did not return the format we asked for.")
    return value
