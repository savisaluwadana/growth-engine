# Setup help

## Social channels in Postiz

Your own Postiz needs its own developer app for each network. Put the app's ID and secret in `.env`, then run `docker compose up -d` again. Follow the guide for each network at https://docs.postiz.com. Meta and TikTok reviews can take weeks, so apply early. LinkedIn is usually a quicker place to start.

**Groups matter.** Each channel must be in a Postiz group whose name is the same as `postiz_group` in the brand file. The hub refuses to make a draft if it is not. This is what stops one venture's post going to another venture's account.

After you create your Postiz account, set `POSTIZ_DISABLE_REGISTRATION=true` in `.env` and run `docker compose up -d`.

## Instagram pictures

Instagram, Facebook, Threads, TikTok and Pinterest fetch pictures and videos themselves, so the files must be on the internet. Drafts work without this, but publishing does not. LinkedIn, X and most others do not need it.

1. Make a free Cloudflare account and a bucket under **R2**. Give the bucket a public address.
2. Make an API token for that bucket.
3. In `.env`, set `POSTIZ_STORAGE_PROVIDER=cloudflare`, fill in the five `CLOUDFLARE_` lines, and run `docker compose up -d`.

Anyone who has the address of a file can see it. That is fine for posts, which are public anyway.

If you add your own pictures inside Postiz, you need this for every network.

## The hub

After changing `.env`, run `docker compose up -d --force-recreate hub`. To see what it is doing: `docker compose logs hub`.

## If you used an older version

This version keeps its data in one file and does not read your old Baserow. If you have ideas there that you want to keep, export the table from Baserow first and add them again. Then run `python3 ge.py init` and `docker compose up -d --build --remove-orphans`.

## If your computer struggles

Everything at once is heavy, so apps sleep until they are needed, and with little free memory only one heavy part runs at a time. See [sleeping.md](sleeping.md). Set parts you do not use to **Off** under Connections. Nod and Sellbird do not have to run at the same time as the rest, but Sellbird's news reaches the hub only while it is on. It keeps trying for about two days.

## Turning it off and on

`docker compose stop` stops everything and keeps your data. `docker compose up -d` starts it again. Never use `docker compose down -v`: the `-v` deletes all your data.

A scheduled post only goes out if Postiz is running at that time.

## Backups

Every day the hub saves a copy of all your data in `.ge/backups`, for 14 days. To have it outside this computer too, copy that folder. Keep a copy of `.env` in a password manager. Your contacts live in `outreach/`: copy that folder too, and keep it private. Postiz's own calendar is not in these copies yet.

To go back to a copy: stop the platform, then run `docker compose run --rm --no-deps --entrypoint sh hub -c "cp /app/.ge/backups/growth-2026-12-29.db /data/growth.db && rm -f /data/growth.db-wal /data/growth.db-shm"` with the date you want, and start again.

## Problems

- **An idea stays "Being made"**: look under **Activity**. It says what the platform waits for. `docker compose logs hub` says more.
- **Something keeps restarting**: give Docker more memory, and set parts you do not use to **Off**.
- **"Nothing sleeps yet"**: the helper is not running. Start the platform with the Mac app, or keep `python3 ge.py power` open.
