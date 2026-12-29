# Tests

## Already checked (29 December 2026)

Real here: the hub, HyperFrames 0.10.81, the Kokoro voice, Sellbird 0.5.0, and Temporal 1.28.1 with Postgres. **Stand-ins:** Postiz, the AI model, Docker, OpenShorts, Twenty, OpenRouter and fal.

| Test | What it shows |
|---|---|
| `tests/unit` | Data, brand files, keys, and the brain with a clock that the test moves: batching, order, low memory, habits, scheduled posts, and staying awake when the schedule cannot be read |
| `tests/e2e/brain.py` | You approve three ideas. The maker starts once, then Postiz starts once, three drafts appear, and everything sleeps. The next idea gets your reason for a rejection. |
| `tests/e2e/run.py` | One draft per channel. Brands never mix. A lost answer or Postiz being down never makes a double. Banned claims and wrong groups are stopped. |
| `tests/e2e/parts.py` | Five real slides of 1080 x 1350, a real video with voice and music, clips, the tools for Nod, and the real Sellbird |
| `tests/e2e/writers.py` | A model, or an AI app without any AI key, designs slides and videos. Unsafe pages, cut off words and invented numbers are refused. `catch_up` stays inside one brand. |
| `tests/e2e/generate.py` | Paid pictures and videos: limits, no double charge, and keys that go nowhere else |
| `tests/e2e/customers.py` | Twenty: no doubles, no mixing of ventures, and your own changes stay. It follows the source code of version 2.76.0. |
| `tests/e2e/server.py` | Start today, the private address, switching the server off, and the setup script with a stand-in for Azure |
| `tests/e2e/dashboard.py` | Your screens: signing in, approving, files, keys, activity, data and numbers |

**Temporal without Elasticsearch.** The real server ran with only Postgres, with the same searches that Postiz uses. A planned post became due while the server was stopped. After the server came back, it went out once.

Sound was measured, not listened to, so play one video yourself.

## Not checked yet

- **The real Azure.** Microsoft's own tool checked the format of `main.bicep`, and a stand-in tested the script. The timer, the start link, the server and Tailscale need their first real run.
- Starting `compose.yaml` and building its images. The format is valid, but image downloads are blocked in the test workspace.
- The real Postiz, a real AI model, a live last30days search and the real OpenShorts
- The Mac app on a real Mac, Link Nod with Docker, and the free memory reading on a Mac
- Nod's bots with a real AI model, and Claude Code designing a video by itself
- Sleeping with the real Docker, and how much memory it saves on your Mac
- The real Twenty with more than one workspace
- Sending a real email, and publishing a real post

## Your turn, on your own computer

1. **Mac app:** press Start, make a test workspace, and add your keys under Connections.
2. **One draft:** approve one text idea and watch **Activity**. The draft should appear in Postiz.
3. **Several at once:** approve three pictures quickly. The video maker should start once, and Postiz after it.
4. **Real post:** take a draft with a picture on a test account, schedule it for 40 minutes later, and see Postiz sleep, wake and post it.
5. **No mix-ups:** approve one idea for each of two brands. Check every draft's account and tone.
6. **Failure:** run `docker compose stop postiz` while a draft is being made. In the end you should have exactly one draft per channel.
7. **Carousel and video:** approve one of each. Check the look and the text, and listen to the voice.
8. **A reason:** reject an idea and say why. Look if the next ideas are better.
9. **Nod:** ask Penny for one idea. It should appear under Ideas.
10. **Sellbird:** send yourself one approved email, answer it, and look for the reply under Leads.
11. **Results:** a day after your first real post, look at the dashboard.

## Run the automatic tests

```bash
python3 -m unittest discover tests/unit
python3 tests/e2e/run.py
python3 tests/e2e/dashboard.py
python3 tests/e2e/customers.py
python3 tests/e2e/server.py
```

The others need the video maker. Read the note at the top of each file first.
