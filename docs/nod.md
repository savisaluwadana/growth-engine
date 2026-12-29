# Nod, your chat assistant

Nod is the agent you talk to. It is free and made by the n8n team. It runs as its own app, next to this project, and reaches your shared notes through the hub.

## Set it up

The easy way is **Link Nod** in the [Mac app](mac-app.md#link-nod), or `python3 ge.py nod-setup` without the app. Nod then runs as a small server, already connected to your workspaces, and both the Nod app and our app can use it.

You can also keep the normal Nod app on its own:

1. Install Nod from https://nod.n8n.io and connect an AI model. Pick a strong model, because Nod's own tests show small ones make more unsafe choices.
2. In Nod, open **Apps > Connect MCP**:
   - Name: `Growth Engine`
   - Address: `http://127.0.0.1:8090/mcp`
   - Sign in with an **access token**: copy `HUB_TOKEN` from your `.env`
3. Paste [nod/setup-prompt.md](../nod/setup-prompt.md) into Nod's main chat. It creates the four bots.
4. Say: "List my brands". You should see them.

This way its chats are not shown in our app, because the normal Nod app keeps its window closed to other apps.

## The bots

| Bot | Job |
|---|---|
| Scout | Finds customer problems and content that works |
| Penny | Plans posts, carousels, videos and clips |
| Hunter | Watches the sales pipeline and tells you who needs you |
| Kit | Looks for new skills |

## What Nod can and cannot do here

It can read brands, findings, briefs, posts, results and leads. It can start research, and suggest findings, briefs and skills. Everything it adds waits for you.

The hub gives it no way to accept, approve, send or publish. Keep Postiz, Baserow and Sellbird logins, and `DASHBOARD_KEY`, out of Nod, or it could reach them that way.

## Privacy

- What Nod reads goes to the AI provider you choose. That includes leads' names, companies and replies. The hub leaves out their email addresses.
- The normal Nod app shares basic usage data with n8n unless you switch it off in Settings > Privacy & data.
- Nod is a research preview. Schedules run only while your computer is on.
