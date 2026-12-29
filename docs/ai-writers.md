# Who writes: an AI model, or Claude Code and Codex

Each workspace has one of two writers. Change it under **Connections**, or in the settings of the workspace.

| | AI model with a key | Your AI app, through MCP |
|---|---|---|
| Who thinks | A model such as DeepSeek, through OpenRouter | Claude Code or Codex |
| Cost | You pay OpenRouter for what you use | No key. It uses your own plan and its limits |
| Works by itself | Yes | No, only when you ask it |
| Good for | Daily posts | Videos you want to shape yourself |

Both write the captions, the slides and the voice, and both design the video. HyperFrames then makes the video on your own computer, at no cost. Whoever writes, you approve the idea and publish the draft.

## 1. An AI model with a key

In `.env`, or on the start screen of the Mac app:

```
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=your OpenRouter key
LLM_MODEL=deepseek/deepseek-v4.1-flash-1017
```

Then run `docker compose up -d` and `python3 ge.py setup`. Model names change, so check yours on openrouter.ai.

For each video the model gets three tries to make a good design. If it fails, the simple brand template is used.

## 2. Claude Code or Codex

Connect it once. The token is `HUB_TOKEN` in your `.env` file.

```bash
claude mcp add --transport http growth-engine http://127.0.0.1:8090/mcp --header "Authorization: Bearer YOUR_HUB_TOKEN"
```

```bash
export GROWTH_HUB_TOKEN=YOUR_HUB_TOKEN
codex mcp add growth-engine --url http://127.0.0.1:8090/mcp --bearer-token-env-var GROWTH_HUB_TOKEN
```

Set the workspace to **Claude Code or Codex, when I ask**, approve an idea, and say:

> Use growth-engine. Take the approved ideas of my-brand, design the videos with HyperFrames, look at each preview and improve it, then save the videos and the captions.

The app reads the idea and the brand rules, designs the scenes, gets a picture of each scene back, fixes what looks wrong, and saves the result. The platform adds the voice and music, and Postiz gets a draft.

It can also work on an idea that you have not approved yet. Nothing is made until you approve it. If a workspace has no AI key and uses only this way, that is fine.

## What an AI may put in a video

It sends drawings, words and motion (HTML, SVG and CSS). Scripts, links, files and outside images are refused, because the page opens next to your private apps. Also refused: banned claims, names of your other brands, numbers that are not in the idea or the brand facts, and words that are cut off or cannot be read.

## Extra: realistic pictures and film

HyperFrames makes designed, animated videos. It cannot film a person or a street. For that you can add a paid picture or video model from OpenRouter, or another service with an MCP server and a key, under **Connections > Extra**.

It is **switched off** until you give a workspace a monthly limit. A paid request is never repeated by itself. Instagram and Facebook may ask you to label realistic AI pictures. Set that label yourself.
