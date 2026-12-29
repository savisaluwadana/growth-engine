"""Builds the n8n workflow from workflows/src and installs it."""
import hashlib
import json
import os
import subprocess

from . import for_n8n
from .config import ROOT, STATE_DIR, Problem

WORKFLOW_ID = "growthBriefToDraft"
NAME = "Brief to Postiz drafts"
CREDENTIALS = {"baserow": ("growthBaserow", "Growth: Baserow"), "hub": ("growthHub", "Growth: Hub")}


def credentials(settings, state):
    # The AI key and the Postiz key stay in the hub, so a new key works at once and n8n never holds one.
    values = {"baserow": f"Token {state['token']}", "hub": f"Bearer {for_n8n.key(settings)}"}
    return [{"id": CREDENTIALS[k][0], "name": CREDENTIALS[k][1], "type": "httpHeaderAuth",
             "data": {"name": "Authorization", "value": v}} for k, v in values.items()]


def build(settings, state):
    rows = f"{settings.baserow_url_for_n8n}/api/database/rows/table"
    hub = settings.hub_url_for_n8n + for_n8n.PATH.rstrip('/')
    postiz = f"{hub}/postiz"
    tables, options = state["tables"], state["options"]
    named = "user_field_names=true"
    nodes, links = [], {}

    def add(name, kind, version, parameters, position, **extra):
        nodes.append({"id": name.lower().replace(" ", "-").replace("?", ""), "name": name, "type": f"n8n-nodes-base.{kind}",
                      "typeVersion": version, "position": [position[0] * 220, position[1] * 180],
                      "parameters": parameters, **extra})

    def code(name, file, position):
        source = (ROOT / "workflows/src" / file).read_text(encoding="utf-8")
        add(name, "code", 2, {"jsCode": source}, position)

    def http(name, credential, method, url, position, body=None, retry=True, timeout=30000, **extra):
        parameters = {"method": method, "url": url, "authentication": "genericCredentialType",
                      "genericAuthType": "httpHeaderAuth", "options": {"timeout": timeout}}
        if body:
            parameters.update(sendBody=True, specifyBody="json", jsonBody=body)
        if retry:
            extra.update(retryOnFail=True, maxTries=3, waitBetweenTries=3000)
        cid, cname = CREDENTIALS[credential]
        add(name, "httpRequest", 4.2, parameters, position,
            credentials={"httpHeaderAuth": {"id": cid, "name": cname}}, **extra)

    def check(name, expression, position):
        add(name, "if", 2.2, {"conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "combinator": "and", "conditions": [{"id": "c", "leftValue": f"={{{{ {expression} }}}}", "rightValue": "",
                "operator": {"type": "boolean", "operation": "true", "singleValue": True}}]}, "options": {}}, position)

    def connect(source, target, output=0):
        outputs = links.setdefault(source, {"main": []})["main"]
        while len(outputs) <= output:
            outputs.append([])
        outputs[output].append({"node": target, "type": "main", "index": 0})

    approved = options["briefs"]["approved"]
    status = options["content"]

    add("Every 2 minutes", "scheduleTrigger", 1.2, {"rule": {"interval": [{"field": "minutes", "minutesInterval": 2}]}}, (0, 0))
    add("Run now", "manualTrigger", 1, {}, (0, 1))
    http("Say hello", "hub", "GET", f"{hub}/hello", (1, 1), retry=False, timeout=5000, onError="continueRegularOutput", alwaysOutputData=True)
    http("Get approved briefs", "baserow", "GET",
         f"{rows}/{tables['briefs']}/?{named}&size=50&filter__Status__single_select_equal={approved}", (1, 0))
    check("Any approved?", "$json.results.length > 0", (2, 0))
    http("Get brands", "baserow", "GET", f"{rows}/{tables['brands']}/?{named}&size=200", (3, 0))
    http("Get channels", "baserow", "GET", f"{rows}/{tables['channels']}/?{named}&size=200", (4, 0))
    http("Get Postiz channels", "hub", "GET", f"{postiz}/integrations", (5, 0), alwaysOutputData=True)
    code("Plan jobs", "plan.js", (6, 0))
    check("Safe to run?", "$json.ok", (7, 0))
    add("One at a time", "splitInBatches", 3, {"batchSize": 1, "options": {}}, (8, 0))
    code("Finished briefs", "finished_briefs.js", (9, -1))
    http("Mark brief as drafted", "baserow", "PATCH", f"={rows}/{tables['briefs']}/{{{{ $json.brief_id }}}}/?{named}", (10, -1),
         body='{"Status": "drafted", "Note": ""}')

    http("Find content row", "baserow", "GET",
         f"={rows}/{tables['content']}/?{named}&filter__Key__equal={{{{ encodeURIComponent($json.key) }}}}", (9, 1))
    check("Already drafted?", "Boolean($json.results[0]?.['Postiz post ID'])", (10, 1))
    check("Row exists?", "$json.results.length > 0", (11, 1))
    http("Create content row", "baserow", "POST", f"{rows}/{tables['content']}/?{named}", (12, 2), retry=False, body=(
        "={{ JSON.stringify({ Key: $('One at a time').first().json.key, Brand: [$('One at a time').first().json.brand_id], "
        "Brief: [$('One at a time').first().json.brief_id], Channel: [$('One at a time').first().json.channel_id], "
        "Status: 'writing' }) }}"))
    code("Row ready", "row_ready.js", (13, 1))
    check("Has a caption?", "$json.caption !== ''", (14, 1))
    code("Build prompt", "build_prompt.js", (15, 2))
    http("Write caption", "hub", "POST", f"{hub}/ai", (16, 2),
         body="={{ JSON.stringify($json) }}", timeout=120000)
    code("Check caption", "check_caption.js", (17, 2))
    check("Caption is fine?", "$json.ok", (18, 2))
    http("Save caption", "baserow", "PATCH", f"={rows}/{tables['content']}/{{{{ $json.row_id }}}}/?{named}", (19, 2),
         body="={{ JSON.stringify({ Caption: $json.caption, Status: 'ready' }) }}")
    code("Caption ready", "caption_ready.js", (20, 1))
    http("Look for this draft", "hub", "GET",
         f"={postiz}/posts?startDate={{{{ encodeURIComponent($json.search_from) }}}}&endDate={{{{ encodeURIComponent($json.search_to) }}}}", (21, 1))
    code("Match draft", "match_draft.js", (22, 1))
    check("Already in Postiz?", "$json.postiz_id !== ''", (23, 1))
    # No automatic retry: if the answer gets lost, a retry would create a second draft.
    http("Create Postiz draft", "hub", "POST", f"{postiz}/posts", (24, 2), retry=False, timeout=60000,
         body="={{ JSON.stringify($json.draft) }}", onError="continueErrorOutput")
    code("Draft ID", "draft_id.js", (25, 1))
    http("Save draft ID", "baserow", "PATCH", f"={rows}/{tables['content']}/{{{{ $json.row_id }}}}/?{named}", (26, 1),
         body="={{ JSON.stringify({ 'Postiz post ID': $json.postiz_id, 'Drafted at': $json.drafted_at, Status: 'drafted' }) }}")
    code("Postiz refused", "postiz_refused.js", (25, 3))
    report = "={{ JSON.stringify({ Status: 'error', Note: $json.reason }) }}"
    http("Tell the person", "baserow", "PATCH", f"={rows}/{tables['briefs']}/{{{{ $json.brief_id }}}}/?{named}", (26, 3), body=report)
    http("Report unsafe brief", "baserow", "PATCH", f"={rows}/{tables['briefs']}/{{{{ $json.brief_id }}}}/?{named}", (8, 2), body=report)
    code("Job result", "job_result.js", (27, 1))

    for source, target, *output in [
        ("Every 2 minutes", "Say hello"), ("Run now", "Say hello"), ("Say hello", "Get approved briefs"), ("Get approved briefs", "Any approved?"), ("Any approved?", "Get brands"),
        ("Get brands", "Get channels"), ("Get channels", "Get Postiz channels"), ("Get Postiz channels", "Plan jobs"),
        ("Plan jobs", "Safe to run?"), ("Safe to run?", "One at a time"), ("Safe to run?", "Report unsafe brief", 1),
        ("One at a time", "Finished briefs"), ("One at a time", "Find content row", 1),
        ("Finished briefs", "Mark brief as drafted"), ("Find content row", "Already drafted?"),
        ("Already drafted?", "Job result"), ("Already drafted?", "Row exists?", 1), ("Row exists?", "Row ready"),
        ("Row exists?", "Create content row", 1), ("Create content row", "Row ready"), ("Row ready", "Has a caption?"),
        ("Has a caption?", "Caption ready"), ("Has a caption?", "Build prompt", 1), ("Build prompt", "Write caption"),
        ("Write caption", "Check caption"), ("Check caption", "Caption is fine?"), ("Caption is fine?", "Save caption"),
        ("Caption is fine?", "Tell the person", 1), ("Save caption", "Caption ready"), ("Caption ready", "Look for this draft"),
        ("Look for this draft", "Match draft"), ("Match draft", "Already in Postiz?"), ("Already in Postiz?", "Draft ID"),
        ("Already in Postiz?", "Create Postiz draft", 1), ("Create Postiz draft", "Draft ID"),
        ("Create Postiz draft", "Postiz refused", 1), ("Postiz refused", "Tell the person"), ("Draft ID", "Save draft ID"),
        ("Save draft ID", "Job result"), ("Tell the person", "Job result"), ("Job result", "One at a time"),
    ]:
        connect(source, target, *output)

    return {"id": WORKFLOW_ID, "name": NAME, "nodes": nodes, "connections": links, "active": False,
            "settings": {"executionOrder": "v1", "timezone": settings.get("TIMEZONE", "Asia/Colombo"),
                         "saveDataSuccessExecution": "all", "saveDataErrorExecution": "all"}}


def run_in_n8n(script, stdin=""):
    """Runs a small shell script where the n8n command lives."""
    if not os.environ.get("GE_N8N_LOCAL"):  # it may be asleep
        subprocess.run(["docker", "compose", "start", "n8n"], capture_output=True, cwd=ROOT, check=False)
    command = ["sh", "-c", script] if os.environ.get("GE_N8N_LOCAL") else \
        ["docker", "compose", "exec", "-T", "n8n", "sh", "-c", script]
    try:
        done = subprocess.run(command, input=stdin, text=True, capture_output=True, cwd=ROOT, encoding="utf-8")
    except FileNotFoundError:
        raise Problem("Docker was not found. Install Docker Desktop and start it.") from None
    if done.returncode:
        raise Problem(f"n8n did not accept this:\n{(done.stdout + done.stderr)[-1200:]}")
    return done.stdout


def install(settings, state, once=False):
    """With "once" it does nothing when this exact version is already in n8n, because an import switches the workflow off."""
    parts = [json.dumps(credentials(settings, state)), json.dumps([build(settings, state)])]
    version = hashlib.sha256("".join(parts).encode()).hexdigest()
    note = STATE_DIR / "workflow-installed"
    if once and note.exists() and note.read_text() == version:
        return False
    # Passwords go in through standard input and the temporary file is removed, even after an error.
    keep = "umask 077; f=$(mktemp); trap 'rm -f \"$f\"' EXIT; cat > \"$f\"; "
    run_in_n8n(keep + 'n8n import:credentials --input="$f"', parts[0])
    # "import" always switches the workflow off, so a change never goes live by accident.
    run_in_n8n(keep + 'n8n import:workflow --input="$f"', parts[1])
    STATE_DIR.mkdir(mode=0o700, exist_ok=True)
    note.write_text(version)
    return True
