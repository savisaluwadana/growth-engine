# Apps that sleep

Baserow and the hub always run. Everything else sleeps until something needs it, and starts by itself. Set each app under **Connections > Apps on this computer**:

| Choice | What it does |
|---|---|
| Only when needed | Sleeps after about 10 minutes without work. This is the usual choice. |
| Always on | Never sleeps |
| Off | Never starts. Twenty and OpenShorts are off at first. |

| App | Wakes up when |
|---|---|
| Postiz | A draft is made, a scheduled post goes out in 10 minutes, the daily numbers are read, or you open it |
| n8n | An approved idea needs its captions and drafts, or you open it |
| Pictures and videos | An approved idea needs them, or Claude Code or Codex wants to see a preview |
| OpenShorts | You approve a long video |
| Twenty | There are new people or replies, or you open it |

Waking up takes a minute or so. When you open a sleeping tool, the page waits and then opens it.

## Your scheduled posts

Postiz can only sleep after the hub has read your schedule. It wakes 10 minutes before the next post, and stays awake until the post is out. If the schedule cannot be read, Postiz stays awake. Without a Postiz key it also stays awake.

**Your Mac itself must still be awake** when a post goes out. Closing the app window is fine. After a restart of your Mac, open the app once, or nothing wakes up.

## How it works

The hub cannot control Docker, on purpose, because it works with text from the internet and from AI. It only writes what it needs in `.ge/wanted.json`. A small helper on your computer reads that, and starts or stops only the parts it knows. The Mac app starts the helper for you. Without the app, run it yourself:

```bash
python3 ge.py power
```

Without the helper nothing sleeps, and everything works as before.
