# On an Azure server that is only on when you need it

Everything runs on one server. It switches itself off when nothing is left to do, and comes back on when you say so or when a post is due.

```mermaid
flowchart LR
  you["You: Mac or phone"] -- "start link" --> button["Start link"]:::azure
  timer["Timer, every 5 minutes"]:::azure -- "a post or your day is due" --> vm
  button --> vm["The server<br/>hub, video maker, Postiz"]:::azure
  you -- "private, through Tailscale" --> vm
  vm -- "when to wake up" --> timer
  vm -- "copy of your data" --> copies[("Storage")]:::azure
  classDef azure fill:#E1F5EE,stroke:#0F6E56,color:#04342C
```

## What you need

- An Azure account where you are **Owner** of the subscription
- A free Tailscale account, with Tailscale on your Mac and phone. It is the private connection to your server.
- About 45 minutes, most of it waiting

**Azure for Students** works. The script finds a region that your subscription allows. When your credit is used up, Azure stops the subscription, so save a copy of your data before that.

## Set it up

Open https://shell.azure.com, choose Bash, and paste:

```bash
gh auth login
gh repo clone savisaluwadana/growth-engine
cd growth-engine && git switch lean
bash deploy/azure/setup.sh
```

The script asks before it makes anything, and tells you what to click. When it stops halfway, run the last line again. It goes on where it was. In the end it shows your address, your password and your start link.

Then:

1. Open your screens and add your AI model under **Connections**.
2. Open **Posts and calendar**, create your Postiz account, connect one channel, and put it in a group named after the brand. Copy the Postiz key to **Connections**.
3. Tick the channel in **Settings** of the workspace.
4. Press **Start today**, approve one idea, and watch **Activity**.

The server cannot plan around your posts before it has the Postiz key. Add it on the first day.

## A normal day

1. Open your start link. After about 3 minutes your screens work.
2. The day starts by itself: new findings, and three ideas for each workspace. It does this once a day.
3. Approve what you like. The platform makes it and puts drafts in Postiz.
4. Schedule them in Postiz. Posts at about the same time need only one start.
5. Close everything. After 20 quiet minutes the server saves a copy of your data and switches off.

Under **Activity** you can choose a time at which the day starts by itself, keep the server on for one more hour, or switch it off now.

## What it costs

You pay for each hour that the server is on. In December 2026 this size cost about $0.09 an hour in Central India. The disk, the address and the storage cost a little all the time. Look at **Cost Management** in Azure after the first week, and set a budget alert there.

Three things keep a mistake cheap:

- **HOURS_A_DAY** in `.env`, 4 hours at first. After that only a scheduled post keeps it on.
- A helper on the server switches it off when the hub has been silent for 45 minutes.
- Azure switches it off every night at 03:00 Sri Lanka time, whatever happens. So do not schedule posts between 02:30 and 03:30.

## Safety

- Nothing on the internet can open a connection to the server. You reach it only from devices in your own Tailscale network.
- The server's identity may only switch itself off, write its wake up time, and save copies. The timer may only start it.
- The containers cannot use that identity.
- Whoever has your start link can start the server, but cannot open it. To make a new link, open **growth-engine-start** in Azure, choose **Access keys** in its settings, and make a new key.
- The daily copy holds your data, your keys and your connected accounts. It is private, and deleted after 30 days.

## Change settings on the server

```bash
ssh growth@growth-engine
cd /opt/growth-engine && nano .env
docker compose up -d
```

This works from a computer in your Tailscale network, while the server is on. Your social apps' IDs go in this file too. In each network's developer page, use your Postiz address, such as `https://growth-engine.your-name.ts.net:8443`.

**Instagram, Facebook, Threads, TikTok and Pinterest** fetch pictures from the internet, so they need public storage. See [Instagram pictures](setup.md#instagram-pictures).

## Update and remove

```bash
git pull && bash deploy/azure/setup.sh update
bash deploy/azure/setup.sh remove      # deletes the server and all data on it
```

An update keeps your data, your `.env` and your brand files.

## Go back to a copy

The copies are in the storage account, in the container **backups**. Each holds `growth-DATE.db` (your ideas and results), `postiz-DATE.dump` (your calendar and connected accounts), your `.env` and your brand files. Finished videos are not in it.

On a new server, first copy the files into `/opt/growth-engine/.ge/backups`, then:

```bash
sudo systemctl stop growth-keeper
docker compose stop hub postiz
docker compose run --rm --no-deps --entrypoint sh hub -c "cp /app/.ge/backups/growth-2026-12-29.db /data/growth.db && rm -f /data/growth.db-wal /data/growth.db-shm"
docker compose exec -T postiz-db pg_restore -U postiz -d postiz --clean --if-exists < .ge/backups/postiz-2026-12-29.dump
docker compose up -d && sudo systemctl start growth-keeper
```

Use your old `.env` first, or Postiz cannot read its saved accounts.

## What stays on your Mac

Nod and Sellbird. Sellbird sends slowly and waits for answers, which does not fit a server that is off most of the day.

Claude Code and Codex can reach the server too, while it is on. Use `https://growth-engine.your-name.ts.net/mcp` as the address in [ai-writers.md](ai-writers.md).

## When something is wrong

| You see | Do this |
|---|---|
| "No fitting server is available" | Azure for Students allows only a few regions, and they fill up. Try again later, or set `REGION=` and `SIZE=` yourself. |
| Your screens do not open | Is Tailscale on? Did you open the start link 3 minutes ago? |
| It never switches off | Look under **Activity**. It says why it is on. Often the Postiz key is missing. |
| A post did not go out | Look at the runs of **growth-engine-timer** in Azure, and at the post in Postiz |
| Anything else | `ssh growth@growth-engine`, then `journalctl -u growth-keeper -n 50` and `docker compose logs hub --tail 50` |
