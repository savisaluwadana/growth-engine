# Tests

## Already checked (29 December 2026)

With the real n8n 2.50.20 and the real Baserow 3.0.2, and **stand-ins** for Postiz and the AI model:

- **Test 1:** one approved brief becomes one draft per channel
- **Test 3:** two brands in one run, and each account gets only its own text
- **Test 4:** Postiz goes down, or loses its answer after saving. The next run finishes the job with no duplicate
- The 2 minute timer picks up an approved brief by itself and makes one draft
- Banned claims, wrong groups, missing brands and refusals stop the brief with a note
- Research results are saved once, using last30days sample data

## Not checked yet

- Starting `compose.yaml`. Its format is valid, but the images could not be downloaded in the test workspace.
- The real Postiz, a real AI model and a live last30days search
- Publishing a real post

## Your turn, on your own computer

1. **One draft:** approve one brief and run the workflow by hand. The draft should appear in Postiz.
2. **Real post:** add a picture to a draft on a test account, schedule it, and see it go live.
3. **No mix-ups:** approve one brief for each of two brands, then run once. Check every draft's account and tone.
4. **Failure:** run `docker compose stop postiz`, approve a brief and run the workflow. It should fail. Run `docker compose start postiz`, wait until it opens, and run again. You should have exactly one draft per channel.
5. **Results:** not built yet.

## Run the automatic tests

```bash
python3 -m unittest discover tests/unit
```

`tests/e2e/run.py` is for changes to the workflow. Read the note at the top of the file first.
