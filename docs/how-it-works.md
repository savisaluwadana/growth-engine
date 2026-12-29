# How it works

| Part | Job | Holds |
|---|---|---|
| Baserow | Ideas, briefs, captions, status | The truth about what was written |
| Your screens | Workspaces, approving, settings. The Mac app shows them, and the hub serves them. | Your sign-in key |
| Hub | Gives Nod its tools, hears from Sellbird, runs the makers, collects results | Its own token |
| n8n | Writes captions and makes the drafts, every 2 minutes | Keys for Baserow, Postiz and the AI |
| Open Carrusel, HyperFrames, OpenShorts | Pictures, videos, clips | Nothing important |
| Postiz | Drafts, calendar, publishing | Your social accounts |
| last30days | Research, when you or Nod start it | Nothing |
| Sellbird | Email outreach, one copy per brand | That brand's mailbox and contacts |
| Nod | The assistant you talk to | Its own memory |

```
last30days ─┐                                    ┌─> Open Carrusel ─┐
Nod's bots ─┼─> Baserow: findings, briefs ─> Hub ┼─> HyperFrames ───┼─> n8n ─> Postiz drafts ─> you publish
Sellbird ───┘        ^    (you approve)          └─> OpenShorts ────┘                              │
                     └───────────────────────── results, once a day ───────────────────────────────┘
```

## Rules the workflow keeps

- **Drafts only.** It always sends `type: draft` to Postiz.
- **No brand mix-ups.** A brief needs exactly one brand. The channel must belong to that brand here, and be in that brand's group in Postiz. The AI only sees one brand at a time. A caption that names another of your brands is stopped.
- **No duplicates.** Each brief and channel pair has one row in the content table. The caption is saved before the draft is made. If the answer from Postiz is lost, the next run looks for a draft with the same text on the same channel before it makes one. n8n runs one job at a time.
- **Failures wait.** If Postiz or the AI is down, the brief stays approved and the next run tries again.
- **Agents suggest, you decide.** Nod and Sellbird can only add findings, draft briefs and leads. They have no way to approve. Your screens can, so they use a separate key, and refuse other websites and Nod's key.
- **The AI writes words, not designs.** Pictures and videos come from fixed templates, so text from the AI or the internet can never run as code.
- **Problems reach you.** Banned claims, long captions and refusals set the brief to error, with a note.

## Limits

- The banned claim check only finds the exact words you list. Read every draft.
- Clips keep the spoken words of the video. Watch each one, because the rules only check its title and description.
- Results are saved once a day for posts from the last 45 days. Some networks give no numbers.
- Approving a brief again does not rewrite a caption that already has a draft. Make a new brief.
- Up to 200 brands and 200 channels, and 50 approved briefs per run.
- While a run is recovering, do not edit its new draft in Postiz, or it may not be recognised.

## Choices

- **Baserow instead of Saelior** for now. Saelior makes sense when other people approve work or clients need separate workspaces.
- **Checking every 2 minutes instead of webhooks**, so nothing is missed while the computer is off.
- **The other projects are not copied here.** They run as separate services at fixed versions, which keeps updates and licences simple. Postiz and Sellbird are AGPL, and n8n uses its own Sustainable Use licence, so check them before you sell this to others.
- **Research keeps links, not posts.** Reddit limits commercial use of its data. Keep this for your own light research.
