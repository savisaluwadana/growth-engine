# The brain, and apps that sleep

Only the hub always runs. It is small. Everything else sleeps until something needs it, and starts by itself. **Activity** in your screens shows what runs now, why, and every decision before it.

## What it does after you approve

1. **It waits a moment.** After your last approval it waits 45 seconds, and never more than 3 minutes, so five ideas need one start and not five.
2. **It writes the captions.** This needs only the AI model, so nothing has to wake.
3. **It wakes the video maker**, makes every picture and video, and lets it sleep.
4. **Then it wakes Postiz**, makes the drafts, and lets it sleep.

The video maker and Postiz do not run together, unless you use one of them yourself or drafts have waited for more than 20 minutes.

## What else it looks at

| It sees | It does |
|---|---|
| Less than 20% of your memory is free | One heavy part at a time. Parts you opened sleep after 2 minutes. |
| You opened Postiz around this time on 4 of the last 10 days | It is ready before you come |
| How long you are usually away between two visits | Parts you opened stay awake that long, between 4 and 30 minutes. It starts with 10 minutes. |
| How long Postiz needs to start on your computer | It wakes three times that long before a post, and at least 10 minutes |

These are plain rules. They need no AI and cost nothing. What it learned is in `.ge/habits.json`. Delete that file to start again.

## Your choice wins

Set each app under **Connections > Apps on this computer**:

| Choice | What it does |
|---|---|
| Only when needed | The brain decides. This is the usual choice. |
| Always on | Never sleeps |
| Off | Never starts. Twenty, OpenShorts and n8n are off at first. |

When you open a sleeping tool, the page waits and then opens it.

## What it passes on

- **To the AI model:** the posts that worked best, and what you rejected and why. It gets this with every new idea, in at most 1500 characters.
- **To Claude Code, Codex and Nod:** they call `catch_up` first and get what changed since their last visit, what waits, what worked, and what you rejected and why.
- **Never** from one brand to another.

So write a reason when you reject an idea. It is the fastest way to make the next ones better.

## Your scheduled posts

Postiz can only sleep after the hub has read your schedule. It stays awake until the post is out. If the schedule cannot be read, Postiz stays awake. Without a Postiz key it also stays awake.

**Your Mac itself must still be awake** when a post goes out. Closing the app window is fine. After a restart of your Mac, open the app once, or nothing wakes up.

## How it works

The hub cannot control Docker, on purpose, because it works with text from the internet and from AI. It only writes what it needs in `.ge/wanted.json`. A small helper on your computer reads that, starts or stops only the parts it knows, and says how much memory is free. The Mac app starts the helper for you. Without the app, run it yourself:

```bash
python3 ge.py power
```

Without the helper nothing sleeps, and everything else still works.
