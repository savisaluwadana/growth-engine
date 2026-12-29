# The Mac app

One window for all your ventures. Each venture is a **workspace** with its own ideas, leads, channels and sales team. The app is black and white, light or dark (bottom left). The coloured mark at the top left is the venture's own colour, so you always see which one you are in.

## Get it

You need Docker Desktop, Python 3.12 or newer, and Node.js 22 or newer.

```bash
git clone https://github.com/savisaluwadana/growth-engine.git
cd growth-engine/desktop
npm install
npm start
```

To make a real app that you can keep in Applications, run `npm run build`. It appears in the `dist` folder. It is built on your own Mac and not signed by Apple, so it is for you, not for handing out.

On the first screen, press **Start**. It creates your settings, starts everything in Docker, prepares Baserow and puts the workflow in n8n, switched off. After that:

1. Open **Workflows**, create your n8n account, run "Brief to Postiz drafts" once by hand, then publish it. This is still done in n8n.
2. Open **Posts and calendar**, create your Postiz account and connect a channel. Put it in a group with the same name as the workspace.
3. Open **Connections**. Paste your Postiz key, and add an AI model or connect Claude Code or Codex. No file to edit and nothing to restart.
4. Open **Settings** in the workspace and tick the channel.

## What is inside

| Screen | What you do there |
|---|---|
| Dashboard | What waits for you, your views, clicks, replies and likes over 7, 30 or 90 days, what works best, leads by stage, and all workspaces next to each other |
| Ideas | Add, edit, approve or reject. You see the finished slides and videos. |
| Research | Search recent public posts, then keep or drop what you find |
| Leads | People from Sellbird, and who needs an answer |
| Results | The numbers of every post |
| Settings | What the AI may say, channels, colours, voice, music and research |
| Connections | AI model, Claude Code and Codex, who writes for each workspace, Postiz, and which parts are running |
| Tools | Nod, Twenty, Postiz, Sellbird, slide editor, n8n and Baserow, in the same window |

**New workspace** is in the menu at the top left. Each one is saved as a file in `brands/`. Notes you wrote in a brand file yourself are lost when you save its settings here.

Everything also works in a normal browser at http://localhost:8090. Sign in with `DASHBOARD_KEY` from `.env`.

## Link Nod

Press **Link Nod** on the start screen (Command and comma). It starts Nod as a small server on your Mac, using Nod's own server setup, and connects it to your workspaces. Then open **Chat with Nod**, connect an AI model, and paste [nod/setup-prompt.md](../nod/setup-prompt.md) to create the four bots.

**To use the real Nod app too:** press "Show the address and token" on the start screen. In the Nod app, choose **Nod > Replay onboarding > Connect to a server** and enter both. The two apps then show the same bots and chats. The chats you already had in the Nod app stay on their own and are not moved.

Nod's bots are shared by all workspaces. Tell a bot which venture you mean.

## Good to know

- **Memory:** everything at once is heavy, and Nod's server alone may use several GB. 16 GB is a sensible minimum, and more is better. Nod can stay unlinked until you need it.
- **Posts go out only while your Mac is awake** and the platform is running. Closing the app window does not stop the platform. After a restart of your Mac, open the app once. Apps that nobody needs sleep: see [sleeping.md](sleeping.md).
- **Stop** on the start screen stops everything, and then no posts go out.
- **Only you can approve.** The screens use their own key. Nod does not get it, and tools inside the window cannot use the app's controls.
- **Sales settings** are still in the brand file. See [outreach.md](outreach.md).
