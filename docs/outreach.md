# Sellbird, your sales team

Sellbird finds companies, finds the right person, writes personal emails, sends them and handles replies. Each brand has its own copy, with its own mailbox, contacts and settings, in `outreach/<brand>/`.

It works as a team of five agents, and Hunter in Nod reports to you:

| Agent | Job |
|---|---|
| Scout | Scores the companies and people it finds |
| Writer | Writes a short email series for each person |
| Sender | Sends approved emails slowly, inside your daily limit |
| Handler | Reads replies and drafts answers |
| Analyst | Shows what works |
| Hunter (Nod) | Tells you who is waiting for you |

**You approve every email.** The setup always switches approval on, and LinkedIn automation off, because it breaks LinkedIn's rules.

## What you need

- A Claude Pro or Max plan with Claude Code signed in, or a ChatGPT plan with Codex
- A separate domain and mailbox for each brand. Never use your main one for cold email.
- **2 to 4 weeks of mailbox warmup** before the first real emails, so start this early
- An email checker. Without one, Sellbird does not send to the addresses it finds. Its `.env` file explains the choices.

## Set up one brand

1. Fill in `[sales]` in the brand's file. Then run:

```bash
python3 ge.py sales-setup travenzo
```

2. Put the mailbox details in `outreach/travenzo/.env`. For Gmail, then run `python3 ge.py sellbird travenzo gmail auth`.
3. Teach it your product: `python3 ge.py sellbird travenzo train https://your-site.com`. Then run `sales-setup` again, so your brand file wins where they differ.
4. Choose the buying signals: `python3 ge.py sellbird travenzo signals --confirm free`
5. Check the mailbox: `python3 ge.py sellbird travenzo warmup`
6. Open it: `python3 ge.py sellbird travenzo dashboard`. Start and stop the agents inside the dashboard.

Any other Sellbird command works the same way: `python3 ge.py sellbird <brand> <command>`.

## How it shares with the rest

- **In:** `sales-setup` and `python3 ge.py sales-share travenzo` give the agents the customer problems you accepted for that brand.
- **Out:** new people, replies, stages and meetings appear in the **leads** table in Baserow. Each brand's copy signs with its own key, so it can never write to another brand.
- **Learning:** useful replies become new findings, without names. You accept or reject them, and they can turn into posts.

## Rules to follow

Rules for cold email differ by country, and some need permission first. Check the rules for each country you write to. Your real postal address must be in every email. Read Sellbird's [guide](https://github.com/ethanplusai/sellbird/blob/v0.5.0/docs/deliverability.md) before you send.
