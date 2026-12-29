# How it works

| Part | Job | Holds |
|---|---|---|
| Your screens | Workspaces, approving, settings. The Mac app shows them, and the hub serves them. | Your sign-in key |
| Hub | Decides what runs, writes captions, makes the drafts, gives AI apps their tools, hears from Sellbird, collects results | All ideas, captions, results and finished files, and your keys |
| HyperFrames, OpenShorts | Pictures, videos, clips | Nothing important |
| Postiz | Drafts, calendar, publishing | Your social accounts |
| last30days | Research, when you or Nod start it | Nothing |
| Sellbird | Email outreach, one copy per brand | That brand's mailbox and contacts |
| Nod | The assistant you talk to | Its own memory |

```
last30days ─┐                      ┌─> HyperFrames (slides, videos) ─┐
Nod's bots ─┼─> Hub ─> you approve ┼─> OpenShorts (clips) ───────────┼─> Hub ─> Postiz drafts ─> you publish
Sellbird ───┤                      └─> captions only ────────────────┘                             │
AI apps ────┘ <────────────────────── results, once a day ─────────────────────────────────────────┘
```

## Rules the hub keeps

- **Drafts only.** It always sends `type: draft` to Postiz.
- **No brand mix-ups.** A brief needs exactly one brand. The channel must belong to that brand here, and be in that brand's group in Postiz. The AI only sees one brand at a time. A caption that names another of your brands is stopped.
- **No duplicates.** Each brief and channel pair has one row in the captions table. The caption is saved before the draft is made. If the answer from Postiz is lost, the next run looks for a draft with the same text on the same channel before it makes one. Only the hub makes drafts, one idea after the other.
- **Failures wait.** If Postiz or the AI is down, the brief stays approved and the next run tries again.
- **Agents suggest, you decide.** Nod and Sellbird can only add findings, draft briefs and leads. They have no way to approve. Your screens can, so they use a separate key, and refuse other websites and Nod's key.
- **AI designs are checked.** An AI may draw and animate slides and videos, but scripts, links and files are refused, and the page runs without internet.
- **Problems reach you.** Banned claims, long captions and refusals set the brief to error, with a note.

## Limits

- The banned claim check only finds the exact words you list. Read every draft.
- Clips keep the spoken words of the video. Watch each one, because the rules only check its title and description.
- Results are saved once a day for posts from the last 45 days. Some networks give no numbers.
- Approving a brief again does not rewrite a caption that already has a draft. Make a new brief.
- While a run is recovering, do not edit its new draft in Postiz, or it may not be recognised.

## Choices

- **One small file instead of Baserow.** All data is in one SQLite file, which needs almost no memory. You see every table under **Data**, and can download it as CSV.
- **Code in the hub instead of n8n.** The same steps with fewer keys and no second place to configure. n8n is still there for extra workflows of your own.
- **One maker for slides and videos.** Slides are one picture of each scene, so Open Carrusel is not needed.
- **Postiz without Elasticsearch.** Its scheduler, Temporal, searches in the same Postgres server.
- **A small door in front of Postiz.** Postiz refuses to read its own pictures through a private address. So the hub gives it the place on its disk, and the door shows the same picture to you. It also corrects the sign-in cookie on a private address.
- **Checking every few seconds instead of webhooks**, so nothing is missed while the computer is off.
- **The other projects are not copied here.** They run as separate services at fixed versions, which keeps updates and licences simple. Postiz and Sellbird are AGPL, and n8n, when you use it, has its own Sustainable Use licence, so check them before you sell this to others.
- **Research keeps links, not posts.** Reddit limits commercial use of its data. Keep this for your own light research.
