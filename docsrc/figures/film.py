"""Join the slides of the blog page into a video, and draw its preview image.

Build the documentation first, then run ``python docsrc/figures/film.py cinnamon.mp4``.
The video goes to the given path, and is not part of the repository. The preview, which
link previews show, goes to ``source/_extra/blog/preview.png``. The script needs
``playwright`` with Chromium, and ``ffmpeg``.
"""

import argparse
import functools
import subprocess
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

DOCS = Path(__file__).parent.parent
FPS = 30
SECONDS, FADE = 4, 0.6

# The preview sets the last slide of the story beside the title.
PREVIEW = """
document.body.innerHTML = `<div style="display: flex; width: 1200px; height: 627px">
  <div style="width: 540px; padding: 96px 0 0 60px">
    <img src="../_static/logo.svg" style="width: 330px">
    <p style="margin: 48px 0 0; font: 800 50px/1.1 Nunito;
        letter-spacing: -0.02em; text-wrap: balance">
      Declare a configuration once, reuse it in every project</p>
    <p style="margin: 34px 0 0; font: 500 25px 'JetBrains Mono'">
      pip install cinnamon-core</p>
  </div>
  <div id="story" style="width: 630px; margin-top: 36px"></div></div>`;
document.getElementById("story").append(view);
document.querySelectorAll(".ring, .new").forEach((mark) => mark.remove());
"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def draw(url, folder, browser_path):
    """Save the slides and the preview as images, and return the paths of the slides."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=browser_path)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(f"{url}?film", wait_until="networkidle")
        slides = []
        for slide in range(page.evaluate("LAST") + 2):  # the end card is one more
            page.evaluate(f"show({slide})")
            slides.append(folder / f"{slide}.png")
            page.screenshot(path=slides[-1])
        page = browser.new_page(
            viewport={"width": 1200, "height": 627}, reduced_motion="reduce"
        )
        page.goto(url, wait_until="networkidle")
        page.evaluate(PREVIEW)
        page.wait_for_timeout(500)
        page.screenshot(path=DOCS / "source" / "_extra" / "blog" / "preview.png")
        browser.close()
    return slides


def join(slides, video):
    """Show each slide for some seconds, and fade from one to the next."""
    command = ["ffmpeg", "-y", "-loglevel", "error"]
    for slide in slides:
        command += ["-loop", "1", "-framerate", str(FPS), "-t", str(SECONDS + FADE)]
        command += ["-i", slide]
    chain, last = "", "0"
    for i in range(1, len(slides)):
        fade = f"xfade=duration={FADE}:offset={i * SECONDS}"
        chain += f"[{last}][{i}]{fade}[s{i}];"
        last = f"s{i}"
    chain += f"[{last}]scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"
    command += ["-filter_complex", chain, "-c:v", "libx264", "-crf", "6"]
    # A key frame redraws the picture, and would twitch in the middle of a slide.
    command += ["-g", str(SECONDS * FPS), "-sc_threshold", "0", "-bf", "0"]
    command += ["-color_range", "tv", "-colorspace", "bt709", "-color_trc", "bt709"]
    command += ["-color_primaries", "bt709", "-movflags", "+faststart", video]
    subprocess.run(command, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--browser", help="path of a Chromium executable")
    arguments = parser.parse_args()

    handler = functools.partial(Quiet, directory=DOCS / "build" / "html")
    server = ThreadingHTTPServer(("localhost", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://localhost:{server.server_port}/blog/index.html"

    with tempfile.TemporaryDirectory() as folder:
        join(draw(url, Path(folder), arguments.browser), arguments.video)
