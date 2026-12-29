# How it works

| Part | Job | Holds |
|---|---|---|
| Baserow | Ideas, briefs, captions, status | The truth about what was written |
| n8n | Runs the steps every 2 minutes | Keys for Baserow, Postiz and the AI |
| Postiz | Drafts, calendar, publishing | Your social accounts |
| last30days | Research, run by hand | Nothing |

## Rules the workflow keeps

- **Drafts only.** It always sends `type: draft` to Postiz.
- **No brand mix-ups.** A brief needs exactly one brand. The channel must belong to that brand here, and be in that brand's group in Postiz. The AI only sees one brand at a time. A caption that names another of your brands is stopped.
- **No duplicates.** Each brief and channel pair has one row in the content table. The caption is saved before the draft is made. If the answer from Postiz is lost, the next run looks for a draft with the same text on the same channel before it makes one. n8n runs one job at a time.
- **Failures wait.** If Postiz or the AI is down, the brief stays approved and the next run tries again.
- **Problems reach you.** Banned claims, long captions and refusals set the brief to error, with a note.

## Limits

- The banned claim check only finds the exact words you list. Read every draft.
- Approving a brief again does not rewrite a caption that already has a draft. Make a new brief.
- Up to 200 brands and 200 channels, and 50 approved briefs per run.
- While a run is recovering, do not edit its new draft in Postiz, or it may not be recognised.

## Choices

- **Baserow instead of Saelior** for now. Saelior makes sense when other people approve work or clients need separate workspaces.
- **Checking every 2 minutes instead of webhooks**, so nothing is missed while the computer is off.
- **The other projects are not copied here.** They run as separate services at fixed versions, which keeps updates and licences simple. Postiz is AGPL and n8n uses its own Sustainable Use licence, so check both before you sell this to others.
- **Research keeps links, not posts.** Reddit limits commercial use of its data. Keep this for your own light research.
