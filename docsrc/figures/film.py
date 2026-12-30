"""Draw a video, the animation of the README, and the preview of the introduction page.

Build the documentation first, then run ``python docsrc/figures/film.py``. It writes the
preview of links to ``source/_extra/blog/preview.png``, and the animation of the README,
in a light and a dark version, to ``source/_static/figures/``. With a path, as in
``python docsrc/figures/film.py cinnamon.mp4``, it also records the video, which is not
part of the repository. The script needs ``playwright`` with Chromium, and ``ffmpeg``.

The animation of the README shows the page itself. The video tells the same story one
subject at a time, and ``film.js`` holds its scenes.

The page is recorded frame by frame: its timers and its animations advance by the length
of one frame before each picture, so the result does not depend on the speed of the
machine.
"""

import argparse
import functools
import subprocess
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

DOCS = Path(__file__).parent.parent
SOURCE = DOCS / "source"
HERE = Path(__file__).parent
FRAME = 40  # milliseconds, and the clock of the page accepts no fraction of one
FPS = 1000 // FRAME

ADVANCE = """
let last = "";
// Advance every animation by hand, and tell whether the picture changed.
const known = new WeakSet();
window.advance = (step) => {
    let moving = false;
    document.getAnimations().forEach((animation) => {
        if (animation.playState === "finished") return;
        moving = true;
        const time = known.has(animation) ? animation.currentTime + step : 0;
        known.add(animation);
        animation.pause();
        if (time >= animation.effect.getComputedTiming().endTime) animation.finish();
        else animation.currentTime = time;
    });
    const now = document.body.innerHTML;
    const changed = moving || now !== last;
    last = now;
    return changed;
};
"""

# In the README, a pointer shows where a reader clicks.
TOOLS = """
document.body.insertAdjacentHTML("beforeend", `<div id="pointer">
  <svg viewBox="0 0 24 24"><path d="M4 2L20 12L12.5 13.5L16.5 21L13 22.5L9.5 15L4 20Z"
    fill="#fff" stroke="#000" stroke-width="1.5" stroke-linejoin="round"/></svg>
  </div>`);
const pointer = document.getElementById("pointer");
let place = [innerWidth * 0.6, innerHeight * 0.95];
const at = ([x, y], scale = 1) =>
    ({ transform: `translate(${x}px, ${y}px) scale(${scale})` });
pointer.style.transform = at(place).transform;

window.point = (selector) => {
    const box = document.querySelector(selector).getBoundingClientRect();
    const next = [box.left + box.width * 0.6, box.top + box.height * 0.6];
    pointer.animate([at(place), at(next)], { duration: 700, easing: "ease-in-out" });
    place = next;
    pointer.style.transform = at(place).transform;
};
window.press = (selector) => {
    pointer.animate([at(place), at(place, 0.75), at(place)], { duration: 260 });
    document.querySelector(selector).click();
};
// Show one section, with the largest text that lets `fill` fit, and fade it in.
window.present = (selector, fill, reset) => {
    const section = document.querySelector(selector);
    document.querySelectorAll("main > *").forEach((node) =>
        node.classList.toggle("on", node === section));
    fill();
    const content = section.querySelector(".wrap");
    for (let size = 27; size > 10; size -= 0.25) {
        document.documentElement.style.fontSize = `${size}px`;
        if (content.offsetHeight <= innerHeight * 0.93
            && content.offsetWidth <= innerWidth * 0.95) break;
    }
    reset();
    document.getAnimations().forEach((animation) => animation.finish());
    section.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 500 });
};
"""

# The README shows the settings and the runs alone, in the width of its text.
README_STYLE = """
html, body { overflow: hidden; scroll-behavior: auto; }
body > :not(svg, main, #pointer), main > *, #build .text, #build h2, #build .file,
#build pre, .lab .after { display: none !important; }
main > .on { display: grid !important; place-content: center; position: fixed;
    inset: 0; padding: 0; }
#build > .wrap { width: 62rem; max-width: none; padding: 0; }
.lab { grid-template-columns: 27rem 1fr; }
.setting { grid-template-columns: 6.2rem 1fr; }
.chip { min-width: 3.3rem; padding-inline: 0.6rem; }
.steps { margin-top: 0; }
.explain { max-width: none; min-height: 0; }
.tray { min-height: 40.5rem; }
.tray .runs { grid-template-columns: repeat(5, 1fr); }
.rejected .runs { grid-template-columns: repeat(4, 1fr); }
#pointer { position: fixed; z-index: 9; left: 0; top: 0; width: 30px; height: 30px;
    transform-origin: 0 0; }
"""

# The preview sets the runs that the condition leaves beside the title.
PREVIEW = """
showStep(2);
const drawings = document.querySelector("body > svg");
document.body.innerHTML = `<div style="display: flex; width: 1200px; height: 627px">
  <div style="width: 540px; padding: 92px 0 0 60px">
    <img src="../_static/logo.svg" style="width: 330px">
    <p style="margin: 48px 0 0; font: 800 54px/1.08 Nunito;
        letter-spacing: -0.02em; text-wrap: balance">
      Know which runs will fail before you start them</p>
    <p style="margin: 34px 0 0; font: 500 25px 'JetBrains Mono'">
      pip install cinnamon-core</p>
  </div>
  <div id="runs" style="width: 740px; margin: auto; zoom: 0.76"></div></div>`;
document.getElementById("runs").append(tray);
document.body.prepend(drawings);
"""

FULL = "() => { mine.patch_size.push(48); showStep(2); }"
FRESH = "() => { Object.assign(mine, shipped()); written = []; showStep(0); }"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Recorder:
    """Send the frames of a page to ``ffmpeg``."""

    def __init__(self, page, encoder):
        self.page, self.encoder, self.picture = page, encoder, None

    def wait(self, seconds):
        for _ in range(round(seconds * FPS)):
            self.page.clock.run_for(FRAME)
            if self.page.evaluate(f"advance({FRAME})") or not self.picture:
                self.picture = self.page.screenshot()
            self.encoder.stdin.write(self.picture)

    def click(self, selector, then):
        self.page.evaluate(f"point({selector!r})")
        self.wait(0.8)
        self.page.evaluate(f"press({selector!r})")
        self.wait(then)

    def present(self, selector, seconds, fill="() => {}", reset="() => {}"):
        self.page.evaluate(f"present({selector!r}, {fill}, {reset})")
        self.wait(seconds)


@contextmanager
def record(browser, url, size, output, options, scale=1, theme="light"):
    width, height = size
    page = browser.new_page(
        viewport={"width": width, "height": height},
        device_scale_factor=scale,
        color_scheme=theme,
    )
    page.clock.install(time=0)
    page.goto(url, wait_until="networkidle")
    page.clock.pause_at(3_600_000)
    page.add_script_tag(content=ADVANCE)
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe"]
    command += ["-framerate", str(FPS), "-i", "-", *options, str(output)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        yield Recorder(page, encoder)
    if encoder.returncode:
        raise RuntimeError(f"ffmpeg could not write {output}")
    page.close()


def film(browser, url, video):
    """The scenes of ``film.js``, on a stage of their own."""
    options = ["-vf", "scale=out_range=tv:out_color_matrix=bt709,format=yuv420p"]
    options += ["-c:v", "libx264", "-crf", "14", "-movflags", "+faststart"]
    options += ["-color_range", "tv", "-colorspace", "bt709", "-color_trc", "bt709"]
    options += ["-color_primaries", "bt709"]
    with record(browser, url, (1920, 1080), video, options) as recorder:
        recorder.page.add_style_tag(path=HERE / "film.css")
        recorder.page.add_script_tag(path=HERE / "film.js")
        for scene in range(recorder.page.evaluate("scenes")):
            recorder.wait(recorder.page.evaluate(f"play({scene})"))


def animate_readme(browser, url, theme):
    """The three steps of the page, as an image that starts again at its end."""
    output = SOURCE / "_static" / "figures" / f"introduction-{theme}.webp"
    options = [
        "-vf",
        "fps=12.5",
        "-c:v",
        "libwebp_anim",
        "-lossless",
        "1",
        "-loop",
        "0",
    ]
    with record(browser, url, (920, 760), output, options, 1.25, theme) as recorder:
        recorder.page.add_style_tag(content=README_STYLE)
        recorder.page.add_script_tag(content=TOOLS)
        recorder.present("#build", 1.5, FULL, FRESH)
        recorder.click('#build [data-value="32"]', 1.2)
        recorder.click('#build [data-value="16"]', 0.8)
        recorder.click(".steps li:nth-child(2) button", 3)
        recorder.click(".steps li:nth-child(3) button", 3)
        recorder.click('#build [data-value="48"]', 3)


def draw_preview(browser, url):
    page = browser.new_page(
        viewport={"width": 1200, "height": 627}, reduced_motion="reduce"
    )
    page.goto(url, wait_until="networkidle")
    page.evaluate(PREVIEW)
    page.wait_for_timeout(500)
    page.screenshot(path=SOURCE / "_extra" / "blog" / "preview.png")
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, nargs="?")
    parser.add_argument("--browser", help="path of a Chromium executable")
    arguments = parser.parse_args()

    handler = functools.partial(Quiet, directory=DOCS / "build" / "html")
    server = ThreadingHTTPServer(("localhost", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://localhost:{server.server_port}/blog/index.html"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=arguments.browser)
        draw_preview(browser, url)
        for theme in ("light", "dark"):
            animate_readme(browser, url, theme)
        if arguments.video:
            film(browser, url, arguments.video)
        browser.close()
