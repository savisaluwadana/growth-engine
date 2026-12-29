"""Lets an AI design a video for HyperFrames, without ever running its code.

The AI sends HTML, SVG and CSS for each scene. Only drawing and motion get through: no scripts, links, files or fonts.
The page is written again from the parts we allow, so nothing else can hide in it.
"""
import html
import re
from html.parser import HTMLParser

from .config import Problem

TAGS = set("div span p h1 h2 h3 ul ol li strong em b i br small section header footer figure "
           "svg g defs path circle ellipse rect line polyline polygon text tspan lineargradient radialgradient stop clippath mask".split())
EMPTY = {"br"}
SPARE = set("class id style x y x1 y1 x2 y2 cx cy r rx ry fx fy dx dy d points width height viewbox preserveaspectratio transform transform-origin fill "
            "fill-opacity fill-rule clip-rule clip-path mask stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray stroke-dashoffset stroke-opacity "
            "stroke-miterlimit opacity offset stop-color stop-opacity gradientunits gradienttransform spreadmethod clippathunits maskunits "
            "maskcontentunits pathlength font-size font-weight letter-spacing text-anchor dominant-baseline aria-hidden xmlns".split())
OURS = re.compile(r"\b(clip|scene|stage)\b")
MOST_CSS, MOST_HTML = 30_000, 20_000
LEAST, MOST = 3, 8

VIDEO_GUIDE = """Each scene is a stage of exactly 1080 x 1920 pixels (a phone screen). You send the inside of each stage as HTML and SVG, and one CSS text for all of them.

Stage
- The stage already has the brand background, text colour and font. Use var(--background), var(--text) and var(--accent), and mixes of them.
- The stage of scene 1 has the class s1, scene 2 has s2, and so on. Start your selectors with these when a rule is for one scene.
- Keep all words inside this area: 130px from the left, 190px from the right, 340px from the top, 480px from the bottom. Apps put their buttons outside it. Drawings may fill the whole stage.
- Words: headlines 84 to 170px, other text at least 46px. Position things with flex, grid or absolute positions so nothing overlaps or runs out.

Design
- Show the point of each scene, do not only write it. Draw simple objects with SVG: a phone with messages, a clock, a shelf, a chart without invented numbers.
- Give each scene its own layout, and let one idea, shape or object return through the whole video so it feels like one film.
- Big, clear, few words. At most 14 words on screen in a scene. The voice says the rest.

Motion
- Use CSS @keyframes only. Animations start when their scene starts. Always add "both". Stagger things with a delay.
- Bring everything in within 1.6 seconds, then keep something moving slowly until the end, such as a drift of 6 to 8 seconds.
- Do not use "infinite". Do not fade anything out at the end. The next scene cuts in."""

SLIDE_GUIDE = """Each slide is a stage of exactly 1080 x 1350 pixels. You send the inside of each stage as HTML and SVG, and one CSS text for all of them. People swipe through them.

Stage
- The stage already has the brand background, text colour and font. Use var(--background), var(--text) and var(--accent), and mixes of them.
- The stage of slide 1 has the class s1, slide 2 has s2, and so on. Start your selectors with these when a rule is for one slide.
- Keep all words at least 84px from every edge. Drawings may fill the whole stage.
- Words: headlines 72 to 140px, other text at least 38px. Position things with flex, grid or absolute positions so nothing overlaps or runs out.

Design
- Show the point of each slide, do not only write it. Draw simple objects with SVG.
- Give each slide its own layout, and let one idea, shape or object return on every slide so they feel like one set. Something may run over the edge into the next slide.
- The first slide must stop somebody who scrolls: very big words, one strong shape.
- These are still pictures. Do not use animations."""

REFUSED = """Not allowed, and refused: scripts, links, images, files, url() except url(#name), @import, @font-face, font-family, !important, text in CSS content, backslashes in CSS, the class names clip, scene and stage.
Never invent numbers, customers, quotes, prices or results, also not inside drawings. No emoji and no em dashes."""
HEIGHT = {"video": 1920, "carousel": 1350, "image": 1350}


def guide(form):
    return (VIDEO_GUIDE if form == "video" else SLIDE_GUIDE) + "\n\n" + REFUSED


class Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.open, self.words = [], [], []

    def handle_starttag(self, tag, attributes, closed=False):
        if tag not in TAGS:
            raise Problem(f"<{tag}> is not allowed.")
        kept = []
        for name, value in attributes:
            value = value or ""
            if name not in SPARE:
                if name.startswith(("aria-", "role")):
                    continue
                raise Problem(f'The attribute "{name}" is not allowed.')
            if name in ("class", "id") and (OURS.search(value) or not re.fullmatch(r"[\w\s-]*", value) or re.match(r"(root|main|voice|music|cut|opening)\b", value)):
                raise Problem(f'Choose another {name} than "{value[:40]}".')
            style(value)
            kept.append(f' {name}="{html.escape(value)}"')
        self.out.append(f"<{tag}{''.join(kept)}>")
        if tag not in EMPTY:
            if closed:
                self.out.append(f"</{tag}>")
            else:
                self.open.append(tag)

    def handle_startendtag(self, tag, attributes):
        self.handle_starttag(tag, attributes, True)

    def handle_endtag(self, tag):
        if tag in EMPTY:
            return
        if not self.open or self.open[-1] != tag:
            raise Problem(f"</{tag}> closes nothing, or the tags are in the wrong order.")
        self.open.pop()
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        self.out.append(html.escape(data))
        if data.strip():
            self.words.append(data.strip())

    def handle_decl(self, _):
        raise Problem("Send only the inside of the stage, not a whole page.")
    unknown_decl = handle_pi = handle_decl


def style(css):
    """Refuses everything in CSS that loads something, hides words or breaks out of its place."""
    text = re.sub(r"/\*.*?\*/", " ", css, flags=re.S).lower()
    for pattern, reason in (
            (r"[\\<]", "Backslashes and < are not allowed in CSS."), (r"/\*|\*/", "A CSS comment is not closed."), (r"url\((?!\s*[\"']?#)", "url() may only point to #name."),
            (r"@(?!keyframes\b|supports\b|media\b|property\b)", "Only @keyframes is allowed in CSS."), (r"image-set|\bimage\(|\bsrc\b|element\(|cross-fade|paint\(|expression|behavior", "Loading files is not allowed."),
            (r"font-family|\bfont\s*:", "Leave the font as it is. Use font-size and font-weight."), (r"!\s*important", "!important is not allowed."),
            (r"\binfinite\b", '"infinite" is not allowed. Use one long animation.'), (r"content\s*:\s*(?!\s*(\"\"|'')\s*([;}]|$))", 'Only content: "" is allowed. Put words in the HTML.'),
            (r"[.#](clip|scene|stage|root)\b|\[data-|:root|\b(html|body)\b", "Style only your own classes.")):
        if re.search(pattern, text):
            raise Problem(reason)
    depth = 0
    for mark in re.findall(r"[{}]", text):
        depth += 1 if mark == "{" else -1
        if depth < 0:
            break
    if depth:
        raise Problem("The { and } in the CSS do not match.")
    return re.sub(r"/\*.*?\*/", " ", css, flags=re.S)


def clean(css, scenes):
    """The safe version of a design, and the words that each scene shows."""
    if not isinstance(css, str) or not css.strip() or len(css) > MOST_CSS:
        raise Problem(f"The CSS is missing or longer than {MOST_CSS} characters.")
    safe, shown = [], []
    for number, scene in enumerate(scenes, 1):
        try:
            if not isinstance(scene, str) or not scene.strip() or len(scene) > MOST_HTML:
                raise Problem(f"The HTML is missing or longer than {MOST_HTML} characters.")
            work = Cleaner()
            work.feed(scene.strip())
            work.close()
            if work.open:
                raise Problem(f"<{work.open[-1]}> is never closed.")
        except Problem as error:
            raise Problem(f"Scene {number}: {error}") from None
        safe.append("".join(work.out))
        shown.append(work.words)
    try:
        return {"css": style(css), "scenes": safe}, shown
    except Problem as error:
        raise Problem(f"CSS: {error}") from None


def invented(texts, known, scenes):
    """A number that is in none of the things the person wrote."""
    numbers = lambda text: re.findall(r"\d+(?:[.,:]\d+)*", text)  # noqa: E731
    fine = set(numbers(known)) | {str(n) for n in range(1, scenes + 1)}
    return next((n for text in texts for n in numbers(text) if n not in fine), "")


def page(design, scenes, sounds, look, length, height=1920):
    """Our own page around the design. Its CSS sits in a layer, so it can never win from ours."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=1080, height={height}">
<style>
@layer base, design;
@layer base {{
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  ul, ol {{ list-style: none; }}
  .stage {{ background: var(--background); color: var(--text); font-size: 56px; font-weight: 500; line-height: 1.2; overflow-wrap: break-word; }}
  h1, h2, h3 {{ font-weight: 800; line-height: 1.04; letter-spacing: -.025em; text-wrap: balance; }}
}}
@layer design {{
{design['css']}
}}
html, body, #root {{ width: 1080px; height: {height}px; overflow: hidden; background: {look['background']}; }}
#root {{ position: relative; --background: {look['background']}; --text: {look['text']}; --accent: {look['accent']}; }}
.scene, .stage {{ position: absolute; inset: 0; width: 1080px; height: {height}px; overflow: hidden; }}
.stage, .stage * {{ font-family: '{look['font']}', sans-serif; }}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{length:.1f}" data-width="1080" data-height="{height}" data-no-timeline>
{chr(10).join(f'<section id="scene-{n}" class="clip scene" data-start="{start:.1f}" data-duration="{seconds}" data-track-index="0"><div class="stage s{n}">{inside}</div></section>'
              for n, ((start, seconds), inside) in enumerate(zip(scenes, design['scenes'], strict=True), 1))}
{chr(10).join(sounds)}
</div></body></html>"""


def split(answer):
    """Reads the form we ask the AI for. Plain marks work better than JSON for code."""
    pieces = re.split(r"^\W*(CSS|SCENE \d+)\W*$", re.sub(r"^```\w*\s*$", "", answer, flags=re.M), flags=re.M)
    found = dict(zip(pieces[1::2], (p.strip() for p in pieces[2::2])))
    scenes = sorted((k for k in found if k != "CSS"), key=lambda k: int(k[6:]))
    if "CSS" not in found or not scenes:
        raise Problem("Use the marks === CSS === and === SCENE 1 ===, === SCENE 2 === and so on.")
    return found["CSS"], [found[k] for k in scenes]
