# Pictures, carousels, videos and clips

In the **briefs** table, choose a **Format** and set Status to **approved**.

| Format | Made by | You get |
|---|---|---|
| text | n8n | A caption only. Add your own picture in Postiz if you like. |
| image | Open Carrusel | One 1080 x 1350 picture |
| carousel | Open Carrusel | 5 to 8 slides |
| video | HyperFrames | A silent 1080 x 1920 video |
| clips | OpenShorts | Several short clips from one long video |

The hub makes the file first, and "Media status" becomes ready. Then n8n writes the captions and puts everything in Postiz as drafts.

## Good to know

- **Your look:** set colours and a font under `[look]` in the brand file.
- **Change a carousel by hand:** open http://localhost:3055. Its chat needs Claude Code and is not switched on here, but the editor works.
- **Make it again:** clear "Media" and "Media status", then approve the brief again. Do this after changing the angle.
- **Networks differ:** X, Bluesky and Mastodon take 4 pictures at most, so they get only the first slide of a longer carousel. YouTube and TikTok only get videos.
- **TikTok** drafts are set to "only me". Change that in Postiz when TikTok has approved your app.
- **Sound:** videos have no music or voice yet. Add music when you publish.

## Clips from a long video

1. In `.env`, set `COMPOSE_PROFILES=makers,clips` and run `docker compose up -d`. The first build downloads several GB.
2. Make a brief with the format clips, fill in "Source video" and tick "I may use this video". Only use videos that are yours or that you have permission for.
3. Each clip arrives as its own **draft** brief. Open the link in its Media field and approve the ones you like.

A long video can take a long time without a graphics card.
