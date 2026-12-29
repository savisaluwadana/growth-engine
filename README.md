# Growth Engine

One private platform for the research, content and sales of all your ventures. It runs on your own computer and is built from open source projects.

It suggests and prepares everything. **You approve, and you publish.**

| Job | Done by |
|---|---|
| Talk to your team of agents | **Nod**, with four bots: Scout, Penny, Hunter and Kit |
| Find customer problems and content that works | **last30days** and Scout |
| Keep all brands, ideas and leads in one place | **Baserow** |
| Write captions and run the steps | **n8n** |
| Pictures and carousels | **Open Carrusel** |
| New videos, with voice and music | **HyperFrames** and **Kokoro** |
| Shorts from long videos | **OpenShorts** |
| Calendar, drafts and publishing | **Postiz** |
| Find leads, email them and answer (AI sales team) | **Sellbird** |
| Find new skills and check them for safety | **skills.sh**, **SkillSpector** and Kit |

How they fit together: [docs/how-it-works.md](docs/how-it-works.md)

## What you need

- Docker Desktop, with at least 8 GB of memory for Docker. Give it more if you use the makers.
- Python 3.12 or newer, and Git
- An API key for an AI model (OpenRouter by default)
- For Sellbird: a Claude or ChatGPT plan, and a separate mailbox for each brand

## Step 1: the core

```bash
python3 ge.py init          # creates .env with random passwords
docker compose up -d        # the first start builds and downloads a lot, so give it time
python3 ge.py setup         # creates your Baserow account and tables
```

1. **AI model:** put `LLM_API_KEY` and `LLM_MODEL` in `.env`.
2. **Postiz:** open http://localhost:4007 and create your account. Connect a channel and put it in a group named after the brand. Copy your key from Settings > Developers > Public API into `POSTIZ_API_KEY` in `.env`.
3. **n8n:** open http://localhost:5678 and create your account.
4. **Brands:** run `python3 ge.py channels`, copy the IDs into the files in `brands/`, then run:

```bash
python3 ge.py brands        # copies brands to Baserow
python3 ge.py install       # puts the workflow in n8n, switched off
docker compose up -d --force-recreate hub   # reads your new keys
python3 ge.py check         # tells you what still needs fixing
```

Get one post working here before you go on. More help: [docs/setup.md](docs/setup.md)

## Step 2: the agents

- **Nod:** [docs/nod.md](docs/nod.md)
- **Sellbird:** [docs/outreach.md](docs/outreach.md). Start the mailbox warmup now, because it takes 2 to 4 weeks.
- **Clips from long videos:** [docs/making-content.md](docs/making-content.md)
- **Skills:** [docs/skills.md](docs/skills.md)

## Use it

1. Ask Scout in Nod to research a brand, or run `python3 ge.py research into-the-prompt`.
2. In Baserow (http://localhost:8085), accept or reject each row in **evidence**.
3. Ask Penny for post ideas, or add a row to **briefs** yourself. Choose a format and set Status to **approved**.
4. In n8n, open "Brief to Postiz drafts" and run it by hand. When you trust it, publish it and it checks every 2 minutes.
5. Open Postiz, check the drafts and schedule them.

If Status turns to **error**, the Note says what to fix. Set it back to approved when you are done.

## Add a venture

Copy a file in `brands/` and follow [docs/adding-a-brand.md](docs/adding-a-brand.md). Everything else is shared.

## What has been tested

See [docs/tests.md](docs/tests.md). Before you sell this to other people, check the licences: Postiz and Sellbird are AGPL, and n8n has its own licence.
