# Tests

## Already checked (29 December 2026)

With the real n8n 2.50.20 and the real Baserow 3.0.2, and **stand-ins** for Postiz and the AI model:

- **Test 1:** one approved brief becomes one draft per channel
- **Test 3:** two brands in one run, and each account gets only its own text
- **Test 4:** Postiz goes down, or loses its answer after saving. The next run finishes the job with no duplicate
- The 2 minute timer picks up an approved brief by itself and makes one draft
- Banned claims, wrong groups, missing brands and refusals stop the brief with a note
- Research results are saved once, using last30days sample data

**The added parts**, with the real Open Carrusel, HyperFrames 0.10.81, Sellbird 0.5.0 and SkillSpector 2.14.0:

- A carousel brief becomes five real PNG slides, and a video brief a real MP4. Both end up in the right drafts.
- Videos have a voice, music and effects at about -16 LUFS. Each spoken line was found in its own scene. This was measured, not listened to, so play one yourself.
- Banned claims and other brands' names are stopped in slides too
- A long video becomes one draft brief per clip (OpenShorts was a **stand-in**)
- When a maker is off, the brief waits, and the AI is not paid twice
- The hub works with the official MCP client. It refuses a missing token, websites, and any try to approve something.
- Sellbird accepts the settings with approval switched on. Its new people, replies and meetings reach the right brand, and one brand's copy cannot write to another.
- Replies become findings without names, and results are saved once a day per post
- An unsafe or unchecked skill is not installed

**Sleeping apps and Twenty**:

- With a clock that the test moves: apps sleep and wake as needed, Postiz wakes before a scheduled post and waits until it is out, and stays awake when the schedule cannot be read. Docker was a **stand-in**.
- 25 checks for Twenty with the real Baserow (`tests/e2e/customers.py`): no doubles, no mixing of ventures, your own stages and names stay, and sample deals are left out. Twenty was a **stand-in** that follows the source code of version 2.76.0.

**Who writes**, with the real Baserow, n8n and HyperFrames (`tests/e2e/writers.py`, 31 checks):

- A model's design becomes a real video. A script and cut off words are refused, and after three bad tries the template is used. The model was a **stand-in**.
- With no AI key at all, a video, slides and captions went from the MCP tools to Postiz drafts
- The real Claude Code connected to the hub, and the official MCP client used its tools. Claude Code did **not design a video by itself** yet.
- Paid pictures and videos: limits, no double charge, and keys that go nowhere else (`tests/e2e/generate.py`). OpenRouter and fal were **stand-ins**.

**The screens and the Mac app**, on Linux:

- 46 checks with the real Baserow: signing in, approving, keeping workspaces apart, settings, keys typed in the app, who is connected, and the numbers on the dashboard
- The app opened every screen, signed itself in, and started from a fresh folder. Docker was a **stand-in** in that test.
- The real Nod server opened inside the app, signed in, and connected to the hub
- Pages of other tools could not use the app's controls
- An app bundle for Apple silicon Macs could be made, but it was **not opened on a Mac**

## Not checked yet

- Starting `compose.yaml` and building its images. The format is valid, but image downloads are blocked in the test workspace.
- The real Postiz, a real AI model, a live last30days search and the real OpenShorts
- The Mac app on a real Mac, Link Nod with Docker, and the Nod app connected to the same server
- Nod's bots with a real AI model
- Sending a real email with Sellbird
- The helper that lets apps sleep with the real Docker, and the real Twenty with more than one workspace
- Publishing a real post

## Your turn, on your own computer

1. **One draft:** approve one brief and run the workflow by hand. The draft should appear in Postiz.
2. **Real post:** take a draft with a picture on a test account, schedule it, and see it go live.
3. **No mix-ups:** approve one brief for each of two brands, then run once. Check every draft's account and tone.
4. **Failure:** run `docker compose stop postiz`, approve a brief and run the workflow. It should fail. Run `docker compose start postiz`, wait until it opens, and run again. You should have exactly one draft per channel.
5. **Carousel and video:** approve one brief of each format. Check the look and the text, and listen to the voice.
6. **Mac app:** press Start, make a test workspace, and approve one idea from Today.
7. **Nod:** ask Penny for one idea. It should appear in briefs as a draft.
8. **Sellbird:** send yourself one approved email, answer it, and look for the reply in the leads table.
9. **Sleep:** wait 10 minutes and look under Connections. Then schedule a post for 40 minutes later, and see Postiz sleep, wake and post it.
10. **Twenty:** switch it on, connect one venture, and look for a test lead.
11. **Results:** a day after your first real post, look in the results table.

## Run the automatic tests

```bash
python3 -m unittest discover tests/unit
```

`tests/e2e/run.py` is for changes to the workflow, and `tests/e2e/parts.py` for the hub, makers and sales. Read the note at the top of each file first.
