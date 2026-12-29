# Pictures, carousels, videos and clips

In the **briefs** table, choose a **Format** and set Status to **approved**.

| Format | Made by | You get |
|---|---|---|
| text | n8n | A caption only. Add your own picture in Postiz if you like. |
| image | Open Carrusel | One 1080 x 1350 picture |
| carousel | Open Carrusel | 5 to 8 slides |
| video | HyperFrames and Kokoro | A 1080 x 1920 video with a voice, music and sound effects |
| clips | OpenShorts | Several short clips from one long video |

Words and video designs come from an AI model, or from Claude Code or Codex. See [ai-writers.md](ai-writers.md).

The hub makes the file first, and "Media status" becomes ready. Then n8n writes the captions and puts everything in Postiz as drafts.

## Good to know

- **Your look:** set colours and a font under `[look]` in the brand file.
- **Change a carousel by hand:** open http://localhost:3055. Its chat needs Claude Code and is not switched on here, but the editor works.
- **Make it again:** clear "Media" and "Media status", then approve the brief again. Do this after changing the angle.
- **Networks differ:** X, Bluesky and Mastodon take 4 pictures at most, so they get only the first slide of a longer carousel. YouTube and TikTok only get videos.
- **TikTok** drafts are set to "only me". Change that in Postiz when TikTok has approved your app.

## Sound

Set it once per brand, under `[sound]` in the brand file:

- **Voice:** the words on screen are explained by a voice made on your own computer, at no cost. The voice sets how long each scene stays. English has eight voices: af_heart, af_nova, af_sky, am_adam, am_michael, bf_emma, bf_isabella and bm_george. The second letter is f for a woman and m for a man, and bf and bm are British. Spanish, French, Hindi, Italian and Portuguese have one each.
- **Sinhala and Tamil** have no voice in this tool. Those brands get music only.
- **Music:** `calm`, `bright` or `steady` are simple tracks this project makes with code, so there is no music licence to pay for. For better music, put a track you have the rights to in the `music` folder and use its file name.
- **Effects:** a soft whoosh when the scene changes. `false` switches it off.

Songs that are popular on Instagram or TikTok can only be added inside those apps. Business accounts often may not use them, so check first.

The usual open music AI, MusicGen, is not used here because its licence does not allow business use.

## Clips from a long video

1. Under **Connections > Apps on this computer**, set OpenShorts to **Only when needed**. The first build downloads several GB.
2. Make a brief with the format clips, fill in "Source video" and tick "I may use this video". Only use videos that are yours or that you have permission for.
3. Each clip arrives as its own **draft** brief. Open the link in its Media field and approve the ones you like.

A long video can take a long time without a graphics card.
