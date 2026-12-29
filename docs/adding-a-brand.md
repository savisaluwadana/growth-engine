# Add a venture

The easy way is **New workspace** in the [Mac app](mac-app.md). By hand:

1. Copy a file in `brands/`. The file name must be the same as `slug`.
2. Fill in every line. Put only true things in `facts`, because the AI uses them as they are.
3. In Postiz, create a group with the same name as `postiz_group` and move the venture's channels into it.
4. Run `python3 ge.py channels` and copy the IDs into the file.
5. Run `python3 ge.py brands`, then `python3 ge.py check`. The hub reads the files by itself.

Edit brands in these files, not in Baserow. The files win each time you run `ge.py brands`. A brand or channel you remove is switched off in Baserow, never deleted.

Supported now: instagram, instagram-standalone, facebook, linkedin, linkedin-page, threads, x, bluesky and mastodon. For videos also youtube and tiktok.

`[look]` sets the colours and font of pictures and videos. `[sales]` is only needed when the venture starts outreach: see [outreach.md](outreach.md).
