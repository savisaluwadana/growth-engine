# Growth Engine

One private platform that turns real customer problems into posts for all your ventures. It runs on your own computer.

**last30days** finds problems → **Baserow** stores them → **you approve a brief** → **n8n** writes one caption per channel → **Postiz** holds it as a draft → **you publish**.

It never publishes anything by itself.

## What you need

- Docker Desktop, with at least 8 GB of memory for Docker
- Python 3.12 or newer, and Git
- An API key for an AI model (OpenRouter by default)

## Set it up

```bash
python3 ge.py init          # creates .env with random passwords
docker compose up -d        # the first start takes several minutes
python3 ge.py setup         # creates your Baserow account and tables
```

1. **AI model:** put `LLM_API_KEY` and `LLM_MODEL` in `.env`.
2. **Postiz:** open http://localhost:4007 and create your account. Connect a channel and put it in a group named after the brand. Copy your key from Settings > Developers > Public API into `POSTIZ_API_KEY` in `.env`.
3. **n8n:** open http://localhost:5678 and create your account.
4. **Brands:** run `python3 ge.py channels`, copy the IDs into the files in `brands/`, then run:

```bash
python3 ge.py brands        # copies brands to Baserow
python3 ge.py install       # puts the workflow in n8n, switched off
python3 ge.py check         # tells you what still needs fixing
```

More help: [docs/setup.md](docs/setup.md)

## Use it

1. `python3 ge.py research into-the-prompt` adds findings to the **evidence** table in Baserow (http://localhost:8085).
2. Accept or reject each finding.
3. Add a row to **briefs**: one brand, a title and the angle. Set Status to **approved**.
4. In n8n, open "Brief to Postiz drafts" and run it by hand. When you trust it, publish it and it checks every 2 minutes.
5. Open Postiz, check the drafts, add a picture and schedule them.

If Status turns to **error**, the Note column says why. Fix it and set Status to approved again.

## Good to know

- To add a venture, add one file in `brands/`. See [docs/adding-a-brand.md](docs/adding-a-brand.md).
- What was tested and what was not: [docs/tests.md](docs/tests.md)
- What comes next: [docs/roadmap.md](docs/roadmap.md)
- How it works and why: [docs/how-it-works.md](docs/how-it-works.md)
