# Growth Engine

One private platform for the research, content and sales of all your ventures. It runs on your own computer and is built from open source projects.

It suggests and prepares everything. **You approve, and you publish.**

| Job | Done by |
|---|---|
| Talk to your team of agents | **Nod**, with four bots: Scout, Penny, Hunter and Kit |
| Find customer problems and content that works | **last30days** and Scout |
| Keep all brands, ideas and leads, write captions, and decide what has to run | **The hub**, the code in this repo |
| Pictures, carousels and videos with voice and music | **HyperFrames** and **Kokoro** |
| Shorts from long videos | **OpenShorts** |
| Calendar, drafts and publishing | **Postiz** |
| Find leads, email them and answer (AI sales team) | **Sellbird** |
| Find new skills and check them for safety | **skills.sh**, **SkillSpector** and Kit |

**Contents:** [Architecture](#architecture) · [How each workflow works](#how-each-workflow-works) · [The Mac app](#the-mac-app) · [Set it up](#what-you-need) · [Use it](#use-it) · [What you can add](#what-you-can-add)

## The Mac app

One window with a **workspace for each venture**: a dashboard with your numbers, keys and connections without editing files, approve ideas, look at slides and videos, answer leads and see results. Nod, Postiz and Sellbird open inside it, and a Start button runs everything.

```bash
cd growth-engine/desktop
npm install
npm start
```

Guide: [docs/mac-app.md](docs/mac-app.md).

**Rather on a server?** One script puts everything on an Azure server that switches itself off when nothing is left to do: [docs/azure.md](docs/azure.md).

It also works in a browser at http://localhost:8090. The steps below are the same work done in the Terminal.

## Architecture

```mermaid
flowchart TB
  nod["Nod<br/>four bots you chat with"]:::agent
  sell["Sellbird<br/>sales team, one copy per brand"]:::agent
  l30["last30days<br/>public posts, last 30 days"]:::agent
  app["Claude Code or Codex<br/>designs slides and videos, writes posts"]:::agent
  llm["AI model such as DeepSeek<br/>does the same by itself"]:::agent
  hub["Hub<br/>brain, captions, brand checks, safe tools"]:::tool
  base[("One small file<br/>shared memory for all brands")]:::tool
  ok{{"You approve the idea"}}:::you
  vid["HyperFrames + Kokoro<br/>pictures, carousels, videos"]:::tool
  clip["OpenShorts, optional<br/>clips from long videos"]:::tool
  post["Postiz<br/>drafts and calendar"]:::tool
  crm[("Twenty, optional<br/>people, companies, deals")]:::tool
  pub{{"You publish"}}:::you

  nod --> hub
  app -- "MCP" --> hub
  llm -- "key" --> hub
  sell --> hub
  hub <--> base
  hub <-- "people, replies, stages" --> crm
  l30 --> hub
  hub --> ok
  ok -- "text" --> post
  ok -- "wakes it" --> vid -- "then wakes" --> post
  ok --> clip
  clip -- "each clip is a new idea" --> hub
  post --> pub
  pub -. "results, once a day" .-> hub

  classDef agent fill:#EEEDFE,stroke:#534AB7,color:#26215C
  classDef tool fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef you fill:#EFEFEF,stroke:#5E5E5E,color:#2C2C2C
```

Purple parts find and suggest. Green parts store and make. Grey parts are your decisions.

| Layer | Parts | Where it runs |
|---|---|---|
| Your screens | The Mac app, or a browser | Directly on your computer |
| Agents | Nod, Sellbird | Directly on your computer. Nod can also run in Docker, linked to the Mac app. |
| Brain and memory | The hub, with all your data in one SQLite file | Docker, always on |
| Makers | HyperFrames with Kokoro | Docker, asleep until needed |
| Posting | Postiz with its database, Redis and Temporal | Docker, asleep until needed |
| Optional | OpenShorts, Twenty, n8n | Docker, off until you switch them on |
| Outside services | AI model, social networks, outreach mailboxes | Online |

**Rules that hold it together**

1. **Agents suggest, you decide.** The hub gives them no way to approve, send or publish.
2. **Brands never mix.** Every record belongs to one brand, and each channel is checked twice before a draft is made.
3. **No duplicates.** If something fails halfway, the next run finishes the job without posting twice.
4. **Private by default.** Every address is open to your own computer only. The AI apps never get your AI or Postiz key.

How to use DeepSeek, Claude Code or Codex: [docs/ai-writers.md](docs/ai-writers.md)

5. **One owner for each type of data.** There is no shared database. Twenty owns customers, the hub owns ideas and results, Postiz owns the calendar. The hub passes on what changed.
6. **Apps sleep until they are needed.** Only the hub always runs. It wakes the right part, in the right order, and puts it to sleep again. See [The brain](#the-brain).

More detail, limits and reasons: [docs/how-it-works.md](docs/how-it-works.md)

## The brain

The hub decides what runs. These are plain rules, so they cost nothing, and **Activity** in your screens shows each decision with its reason.

| It knows | So it does this |
|---|---|
| What you approved | Waits a moment for more approvals, wakes the video maker once, makes everything, and lets it sleep |
| What is finished | Wakes Postiz only when the files are ready. The two heavy parts do not run together |
| How much memory is free | Below 20%, one heavy part at a time, and it sleeps sooner |
| When you usually come | Has Postiz ready at that time, and keeps it open as long as you usually need |
| When a post goes out | Wakes Postiz at least 10 minutes before. When it is not sure, Postiz stays awake |
| What worked, and what you rejected and why | Passes a short note to the AI model, Claude Code, Codex and Nod, so nobody starts from zero |

More: [docs/sleeping.md](docs/sleeping.md)

## How each workflow works

### 1. Research

1. You run `python3 ge.py research <brand>`, or Scout starts a search from Nod.
2. last30days searches recent public posts for that brand's topics.
3. The AI writes one line per finding in new words. The title, the link and that line are kept, not the full post.
4. Findings appear under **Research** as *new*. You keep or drop them.

**Start today** does this for all workspaces at once and suggests three ideas for each. Press it on the dashboard, or choose a daily time under **Activity**.

### 2. From idea to post

1. Penny suggests a brief, or you write one: one brand, a title, an angle and a format.
2. You press **Approve**. Or you reject it and say why, and the AI reads that next time.
3. The AI writes one caption per channel. A banned claim, a caption that is too long or the name of another brand stops the idea, with a note.
4. The hub wakes Postiz and checks that each channel really belongs to the brand.
5. Postiz gets one **draft** per channel. You check it, schedule it, and it goes out.

### 3. Pictures and carousels

1. The brief's format is *image* or *carousel*, and you approve it.
2. The hub asks the AI for the words only, and checks them against the brand's rules.
3. The AI designs the slides in the brand's colours, or the simple brand template is used. HyperFrames turns them into 1080 x 1350 pictures.
4. They stay on your computer until the drafts are made. Then workflow 2 continues.

### 4. Videos with sound

1. The brief's format is *video*, and you approve it.
2. The writer of that workspace makes the scenes: an **AI model** by itself, or **Claude Code or Codex** when you ask it. It writes the words and designs the drawings and motion.
3. The design is checked in a real browser. Scripts, links, cut off words and invented numbers are refused. Claude Code and Codex get pictures of their own video, so they can improve it.
4. Kokoro speaks each line. The length of the voice decides how long each scene stays.
5. HyperFrames renders a 1080 x 1920 video with music and soft effects, at a normal social media volume.
6. Workflow 2 continues.

### 5. Clips from a long video

1. The brief's format is *clips*. You add the video link and confirm that you may use it.
2. OpenShorts finds the best moments and cuts them into vertical clips.
3. Each clip comes back as its own draft brief. You approve only the ones you like.

### 6. Sales outreach

1. `python3 ge.py sales-setup <brand>` creates a separate Sellbird for that brand and gives it the customer problems you accepted.
2. Its agents work in order: **Scout** scores companies and people, **Writer** writes the emails, **Sender** sends them slowly, **Handler** reads replies and drafts answers, and **Analyst** shows what works.
3. **You approve every email** in Sellbird's own dashboard.
4. New people, replies and meetings appear under **Leads**. Hunter in Nod tells you who is waiting.
5. With [Twenty](docs/customers.md) switched on, they also become people, companies and deals there, and your dashboard shows the deals by stage.

### 7. Learning from results

1. Once a day the hub copies views, clicks, replies and likes from Postiz to **Results**.
2. Useful sales replies become new findings, without names. You accept or reject them.
3. Penny reads both before she suggests the next ideas.
4. The **dashboard** shows what was new each day: views, clicks, replies and likes, by channel and by format, your best posts, and all workspaces next to each other. When one format or channel does clearly better, it says so.

### 8. Finding new skills

1. Kit suggests a skill, or you search with `python3 ge.py skills find "..."`.
2. `python3 ge.py skills check` scans it for hidden or harmful instructions.
3. You accept it under **Data > Skills**, and `python3 ge.py skills install` copies exactly the version that was checked.

### Nod's normal week

| When | Bot | What you get |
|---|---|---|
| Monday 9:10 | Scout | New findings for each brand |
| Monday 11:20 | Penny | Five post ideas per brand to approve |
| Weekdays 8:40 | Hunter | Who is waiting for your answer, and today's meetings |
| First Monday of the month | Kit | Skill suggestions |

These are the times in [nod/setup-prompt.md](nod/setup-prompt.md). Change them as you like. They run only while your computer is on.

## What you need

- Docker Desktop. A Mac with 16 GB should be enough for the core. Give Docker about 6 GB, and 8 GB if you switch on Twenty or OpenShorts.
- Python 3.12 or newer, and Git
- An API key for an AI model (OpenRouter by default), or Claude Code or Codex connected through MCP
- For Sellbird: a Claude or ChatGPT plan, and a separate mailbox for each brand

## Step 1: the core

```bash
git clone https://github.com/savisaluwadana/growth-engine.git
cd growth-engine
python3 ge.py init          # creates .env with random passwords
docker compose up -d        # the first start builds and downloads a lot, so give it time
python3 ge.py power         # lets apps sleep. Keep it running in its own window
```

1. **Your screens:** open http://localhost:8090 and sign in with `DASHBOARD_KEY` from `.env`. The Mac app does this for you.
2. **Postiz:** open http://localhost:4007 and create your account. Connect a channel and put it in a group named after the brand.
3. **Keys:** open **Connections** in your screens. Add an AI model, or connect Claude Code or Codex. Paste your Postiz key from Settings > Developers > Public API. They work at once.
4. **Channels:** tick them in **Settings** of each workspace. Then `python3 ge.py check` tells you what still needs fixing.

Get one post working here before you go on. More help: [docs/setup.md](docs/setup.md)

## Step 2: the agents

- **Nod:** [docs/nod.md](docs/nod.md)
- **Sellbird:** [docs/outreach.md](docs/outreach.md). Start the mailbox warmup now, because it takes 2 to 4 weeks.
- **Clips from long videos:** [docs/making-content.md](docs/making-content.md)
- **Skills:** [docs/skills.md](docs/skills.md)
- **Customers:** [docs/customers.md](docs/customers.md). Add this last.

## Use it

1. Ask Scout in Nod to research a brand, or run `python3 ge.py research into-the-prompt`.
2. In the Mac app, keep or drop each finding under **Research**.
3. Ask Penny for post ideas, or add one under **Ideas**, then press **Approve**.
4. Watch it under **Activity**. The first video of the day takes the longest, because the maker has to wake up.
5. Open Postiz, check the drafts and schedule them.

If an idea says **Needs a fix**, its note says what to change. Approve it again when you are done.

## Add a venture

Choose **New workspace** in the Mac app, or copy a file in `brands/` and follow [docs/adding-a-brand.md](docs/adding-a-brand.md). Everything else is shared.

## What you can add

**None of these are built yet.** They are open source projects that fit, in the order we would add them. Licences were read on 29 December 2026.

| Add | What it would do here | Where it connects | Licence |
|---|---|---|---|
| [Umami](https://github.com/umami-software/umami) | Shows which posts and emails bring people to your website. It also has an MCP server of its own. | Dashboard and results table | MIT |
| [Dub](https://github.com/dubinc/dub) | Short links that count clicks per post | Captions and the results table | AGPL, except its enterprise folders |
| [Listmonk](https://github.com/knadh/listmonk) | Newsletters, for example for Into The Prompt | Accepted findings and published posts | AGPL |
| [Chatwoot](https://github.com/chatwoot/chatwoot) | One inbox for Instagram, Facebook and WhatsApp messages. Meta must approve your app first. | Leads and findings, like Sellbird's replies | MIT, except its enterprise folder |
| [SerpBear](https://github.com/towfiqi/serpbear) | Your places in Google for each search word, with Google Search Console | Dashboard and findings | MIT |
| [Crawl4AI](https://github.com/unclecode/crawl4ai) | Reads competitor pages and your own site for facts and ideas | Findings table | Apache 2.0 |
| [LiteLLM](https://github.com/BerriAI/litellm) | A monthly AI spending limit per brand, and one place to switch models | Between every part and the AI model | MIT, except its enterprise folder |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | AI pictures as backgrounds for slides and videos. Needs a good graphics card, and each image model has its own licence. | The makers | GPL |
| [AgentSDR](https://github.com/Kandid-ai/AgentSDR) | Outreach on LinkedIn and WhatsApp too. Automation can break LinkedIn's rules, so read them first. | Next to Sellbird, into the leads table | MIT |
| [Dittofeed](https://github.com/dittofeed/dittofeed) | Automatic emails for people who signed up | Leads and your own products | MIT |
| [Langfuse](https://github.com/langfuse/langfuse) | Shows what every AI call said and cost | Hub | MIT, except its enterprise folders |
| [ntfy](https://github.com/binwiederhier/ntfy) | Phone alerts when something needs you | Hub | Apache 2.0 or GPL |

**With tools you already have**

- **Sellbird** can send people to any booking page. Put its link in `booking_url` under `[sales]` in the brand file.
- **Nod** can also connect Gmail, Google Calendar, Slack and Notion, and you can talk to it on Telegram or WhatsApp.
- **n8n** is included but off. Switch it on under Connections when you want workflows of your own, such as Google Sheets.
- **Postiz** supports more networks than the brand files allow today, such as Pinterest and Reddit.
- **Saelior** makes sense when a team or clients must approve work in separate workspaces.

**Features to build in this repo**

- **Goals:** you set a target, and a lead agent plans the research, posts and outreach to reach it.
- **A reviewer agent:** sends back weak or unproven work before you see it.
- **Approve from your phone:** a daily message with what is ready.
- **Earned trust:** a type of post that you approved many times without changes can be scheduled by itself. Sales emails always ask.

How to add a new part safely: [AGENTS.md](AGENTS.md). The order of the work: [docs/roadmap.md](docs/roadmap.md).

## What has been tested

The automatic tests pass with the real HyperFrames, Kokoro and Sellbird, and Temporal was tested without Elasticsearch. **The full Docker start, the real Postiz, OpenShorts, the Nod app and a real AI model still need their first run.** The full list is in [docs/tests.md](docs/tests.md).

Before you sell this to other people, check the licences: Postiz and Sellbird are AGPL, Twenty mostly too, and n8n has its own licence.
