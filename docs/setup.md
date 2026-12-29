# Setup help

## Social channels in Postiz

Your own Postiz needs its own developer app for each network. Put the app's ID and secret in `.env`, then run `docker compose up -d` again. Follow the guide for each network at https://docs.postiz.com. Meta and TikTok reviews can take weeks, so apply early. LinkedIn is usually a quicker place to start.

**Groups matter.** Each channel must be in a Postiz group whose name is the same as `postiz_group` in the brand file. The workflow refuses to run if it is not. This is what stops one venture's post going to another venture's account.

After you create your Postiz account, set `POSTIZ_DISABLE_REGISTRATION=true` in `.env` and run `docker compose up -d`.

## Instagram pictures

Drafts work with local storage. To publish on Instagram, Meta must be able to download the picture from the internet. Set `POSTIZ_STORAGE_PROVIDER=cloudflare` and fill in the `CLOUDFLARE_` settings.

## Changing the workflow

Edit the files in `workflows/src` or `growth/workflow.py`, not the workflow inside n8n, or your change is lost at the next install. Then:

```bash
python3 ge.py install
docker compose restart n8n
```

Publish it again in n8n afterwards. You do not need this after changing a key or a model: n8n asks the hub, which uses what you saved under **Connections**.

## The hub

After changing `.env`, run `docker compose up -d --force-recreate hub`. To see what it is doing: `docker compose logs hub`.

## If you started with the first version

```bash
git pull
python3 ge.py init                 # adds the new lines to your .env and keeps the old ones
docker compose up -d --build
python3 ge.py setup                # adds the new tables and columns
python3 ge.py brands
python3 ge.py install
docker compose restart n8n
```

## If your computer struggles

Everything at once is heavy, so apps sleep until they are needed. See [sleeping.md](sleeping.md). Set `COMPOSE_PROFILES=` in `.env` to run without the makers, and add them when you need them. Nod and Sellbird do not have to run at the same time as the rest, but Sellbird's news reaches Baserow only while the hub is on. It keeps trying for about two days.

## Turning it off and on

`docker compose stop` stops everything and keeps your data. `docker compose up -d` starts it again. Never use `docker compose down -v`: the `-v` deletes all your data.

A scheduled post only goes out if Postiz is running at that time.

## Backups

Keep a copy of `.env` in a password manager. Without `N8N_ENCRYPTION_KEY`, n8n cannot read its saved keys. Your ideas live in Baserow: export the tables from its menu now and then. Your contacts live in `outreach/`: copy that folder too, and keep it private. Automatic backups are not built yet.

## Problems

- **"Could not reach http://localhost:8085"**: Baserow is still starting. Wait a few minutes. `docker compose logs baserow` shows progress.
- **Something keeps restarting**: give Docker more memory, or run `docker compose stop postiz` while you only use Baserow.
- **A brief stays "approved"**: the workflow is not published, or a service is down. Look at Executions in n8n.
