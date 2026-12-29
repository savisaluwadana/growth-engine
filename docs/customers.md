# Customers: Twenty

[Twenty](https://github.com/twentyhq/twenty) is an open source customer database (CRM). It is **off** until you switch it on. Without it, your leads stay in the simple list, and everything works.

## Switch it on

1. Open **Connections > Apps on this computer** and set Twenty to **Only when needed**. The first start downloads it. It needs about 2 GB of memory while it is awake.
2. Open **Customers** in the side panel and create your account.
3. Make **one workspace for each venture**. Twenty gives each one its own address, such as http://my-venture.localhost:3020.
4. In that workspace: **Settings > APIs and Webhooks > Create key**. Paste it under **Connections > Customers in Twenty**, next to the right venture.

Two ventures cannot use the same workspace, so customers never mix.

## Who owns what

There is no shared database. Every app keeps its own, and the hub passes on what changed.

| Data | Owner |
|---|---|
| People, companies, deals, notes | Twenty |
| Ideas, findings, posts, results | Baserow |
| Calendar and publishing | Postiz |
| Outreach emails | Sellbird |

Baserow keeps one row per person with the name, the stage and the link to Twenty, so your dashboard also works while Twenty sleeps. When they differ, **Twenty wins**. Email addresses are removed from Baserow after the person is in Twenty.

## What happens by itself

- New people from Sellbird become a person and a company. Somebody who is already in Twenty with the same email address is found, and not changed.
- A reply becomes a note on that person.
- An interested answer, a question or a booked meeting becomes a **deal**. A booked meeting moves a new deal to Meeting. A stage that you chose is never pushed back.
- Your dashboard shows the deals by stage and what they are worth. The invented sample deals that Twenty puts in a new workspace are not counted.

New people are collected and sent every 15 minutes at most, so Twenty does not have to be awake all day. While it is awake, both sides are compared every 2 minutes.

Claude Code, Codex and Nod can read the deals through the hub. They cannot change them.

## Good to know

- Turning it off or pressing Disconnect removes nothing from Twenty.
- `TWENTY_ENCRYPTION_KEY` in `.env` protects what Twenty saves. Keep a copy.
- Twenty is mostly AGPL. That is fine for your own use. Check it before you sell the platform to others.
