"""One small client for any AI service with an OpenAI-style API."""
import json

from .config import Problem
from .http import HttpError, request
from .mcp import reachable

SERVICES = {"openrouter": "https://openrouter.ai/api/v1", "deepseek": "https://api.deepseek.com/v1", "ollama": "http://localhost:11434/v1"}


def ready(settings):
    return bool(settings.get("LLM_API_KEY") and settings.get("LLM_MODEL"))


def chat(settings, messages, timeout=120):
    """The plain answer of the service, or a Problem in words that help when it is about the key, the credit or the model."""
    key = settings.need("LLM_API_KEY")
    try:
        return request("POST", f"{reachable(settings.get('LLM_BASE_URL')).rstrip('/')}/chat/completions", {"model": settings.need("LLM_MODEL"), "messages": messages},
                       {"Authorization": f"Bearer {key}"}, timeout=timeout)
    except HttpError as error:
        reason = {401: "The AI service did not accept the key.", 402: "The credit at your AI service is used up.", 403: "The AI service refused this key for this model.",
                  404: f"The AI service does not know the model {settings.get('LLM_MODEL')}."}.get(error.status)
        if reason:
            raise Problem(f"{reason} Change it in the app, under Connections.") from None
        raise


def models(base, key=""):
    """The text models of a service, with their price when it is known."""
    found = request("GET", f"{reachable(base).rstrip('/')}/models", headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=30)
    out = []
    for model in (found.get("data") or []) if isinstance(found, dict) else []:
        kinds = (model.get("architecture") or {}).get("output_modalities") or ["text"]
        if not model.get("id") or "text" not in kinds:
            continue
        price = ""
        try:
            cost = [float((model.get("pricing") or {})[k]) * 1e6 for k in ("prompt", "completion")]
            price = "Free" if not any(cost) else f"${cost[0]:.2f} in, ${cost[1]:.2f} out" if min(cost) >= 0 else ""
        except (KeyError, TypeError, ValueError):
            pass
        out.append({"id": str(model["id"]), "name": str(model.get("name") or model["id"]), "price": price})
    return sorted(out, key=lambda m: m["name"].lower())


def ask(settings, system, user, timeout=120):
    answer = chat(settings, [{"role": "system", "content": system}, {"role": "user", "content": user}], timeout)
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
