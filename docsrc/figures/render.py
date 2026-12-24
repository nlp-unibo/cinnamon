"""Draw the figures of the documentation.

Run ``python docsrc/figures/render.py`` after a change, and commit the result.
Each figure is written twice to ``source/_static/figures``, for the light and the
dark theme. The script needs ``rsvg-convert`` (librsvg), which turns the text into
outlines, so that a figure looks the same on every machine. The fonts are Noto Sans
and JetBrains Mono.
"""

import re
import subprocess
from html import escape
from pathlib import Path

OUTPUT = Path(__file__).parent.parent / "source" / "_static" / "figures"
SANS = "Noto Sans"
MONO = "JetBrainsMono Nerd Font"
MONO_ADVANCE = 0.6  # width of one JetBrains Mono character, in em

THEMES = {
    "light": {
        "ink": "#3A1E10",
        "muted": "#7A6355",
        "line": "#B08968",
        "panel": "#FBF6EF",
        "panel_line": "#EADBC8",
        "card": "#FFFFFF",
        "card_line": "#DCC5AB",
        "accent": "#A0522D",
        "chip": "#FBE9C6",
        "chip_ink": "#6B3A12",
        "ok": "#2E7D5B",
        "bad": "#B3261E",
        "bad_fill": "#FDF1EF",
        "on_mark": "#FFFFFF",
    },
    "dark": {
        "ink": "#F6EADC",
        "muted": "#C3AE9C",
        "line": "#A98262",
        "panel": "#1F1915",
        "panel_line": "#46372C",
        "card": "#2B221C",
        "card_line": "#5E4A3B",
        "accent": "#E2A13B",
        "chip": "#4B3517",
        "chip_ink": "#F7D491",
        "ok": "#5CC296",
        "bad": "#FF8A7E",
        "bad_fill": "#35201D",
        "on_mark": "#1B1512",
    },
}


class Figure:
    """An SVG drawing in one theme. Coordinates are pixels at natural size."""

    def __init__(self, width, height, theme):
        self.width, self.height = width, height
        self.color = THEMES[theme]
        self.body = []

    def add(self, element):
        self.body.append(element)

    def text(
        self, x, y, value, size=15, color="ink", weight=400, font=SANS, anchor="start"
    ):
        self.add(
            f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" '
            f'font-weight="{weight}" fill="{self.color[color]}" '
            f'text-anchor="{anchor}">{escape(value)}</text>'
        )

    def code(self, x, y, value, size=14, **style):
        self.text(x, y, value, size=size, font=MONO, **style)

    def box(self, x, y, w, h, fill="card", line="card_line", radius=12, dashed=False):
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        self.add(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{self.color[fill]}" stroke="{self.color[line]}" '
            f'stroke-width="1.5"{dash}/>'
        )

    def chip(self, x, y, value, size=13):
        """A highlighted value whose text baseline is ``y``. Returns its right edge."""
        width = len(value) * size * MONO_ADVANCE + 16
        self.add(
            f'<rect x="{x}" y="{y - size - 3}" width="{width}" height="{size + 11}" '
            f'rx="6" fill="{self.color["chip"]}"/>'
        )
        self.code(x + 8, y, value, size=size, color="chip_ink", weight=500)
        return x + width

    def mark(self, x, y, valid, radius=11):
        """A check or a cross in a disc centred on ``x, y``."""
        path = "M-5 0.5L-1.5 4L5 -3.5" if valid else "M-4 -4L4 4M4 -4L-4 4"
        self.add(
            f'<g transform="translate({x} {y})"><circle r="{radius}" '
            f'fill="{self.color["ok" if valid else "bad"]}"/>'
            f'<path d="{path}" fill="none" stroke="{self.color["on_mark"]}" '
            f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></g>'
        )

    def arrow(self, x1, y1, x2, y2, color="line", dashed=False):
        """A curve that leaves and arrives horizontally, with a head at the end."""
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        stroke = self.color[color]
        middle = (x1 + x2) / 2
        self.add(
            f'<path d="M{x1} {y1}C{middle} {y1} {middle} {y2} {x2 - 7} {y2}" '
            f'fill="none" stroke="{stroke}" stroke-width="2"{dash}/>'
            f'<path d="M{x2 - 10} {y2 - 6}L{x2 - 1} {y2}L{x2 - 10} {y2 + 6}Z" '
            f'fill="{stroke}"/>'
        )

    def number(self, x, y, value):
        self.add(f'<circle cx="{x}" cy="{y}" r="15" fill="{self.color["accent"]}"/>')
        self.text(x, y + 5.5, str(value), color="on_mark", weight=700, anchor="middle")

    def write(self, path):
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" '
            f'height="{self.height}" viewBox="0 0 {self.width} {self.height}">'
            f"{''.join(self.body)}</svg>"
        )
        outlined = subprocess.run(
            ["rsvg-convert", "--format=svg"],
            input=svg.encode(),
            check=True,
            capture_output=True,
        ).stdout.decode()
        # A hundredth of a pixel is enough, and more than halves the file.
        path.write_text(
            re.sub(r"\d+\.\d{3,}", lambda n: str(round(float(n[0]), 2)), outlined)
        )


def reuse(theme):
    """One key named by ``study`` brings the four models of ``showcase``."""
    fig = Figure(960, 466, theme)
    changes = [
        [],
        ["dropout=0.3"],
        ["num_heads=6"],
        ["dropout=0.3", "num_heads=6"],
    ]
    for x, width, project, role in (
        (0, 400, "showcase", "declares the alternative values and the condition"),
        (500, 460, "study", "names the key of the model in a task"),
    ):
        fig.box(x + 1, 1, width - 2, 464, "panel", "panel_line", radius=18)
        fig.code(x + 24, 38, project, size=18, weight=700, color="accent")
        fig.text(x + 24, 62, role, size=14, color="muted")
    for row, values in enumerate(changes):
        y = 84 + row * 96
        valid = "num_heads=6" not in values
        style = {} if valid else {"fill": "bad_fill", "line": "bad", "dashed": True}
        for x, width, name, prefix in (
            (20, 360, "model", ""),
            (520, 420, "task", "model."),
        ):
            fig.box(x, y, width, 78, **style)
            fig.code(x + 18, y + 31, name, size=16, weight=700)
            fig.mark(x + width - 26, y + 25, valid)
            if not valid:
                reason = "6 does not divide 64" if name == "model" else "invalid model"
                fig.text(x + width - 46, y + 30, reason, 13, color="bad", anchor="end")
            left = x + 18
            for value in values:
                left = fig.chip(left, y + 60, prefix + value, size=12.5) + 8
            if not values:
                fig.text(left, y + 60, "default values", size=14, color="muted")
        fig.arrow(
            384, y + 39, 517, y + 39, "line" if valid else "bad", dashed=not valid
        )
    return fig


def concepts(theme):
    """From a configuration to a component, on the running example."""
    fig = Figure(960, 262, theme)
    width, step = 207, 251
    titles = ["Configuration", "Registry", "Resolution", "Component"]
    captions = [
        "declares the values",
        "stores it under a key",
        "checks combinations",
        "is constructed and run",
    ]
    for i, (title, caption) in enumerate(zip(titles, captions)):
        x = i * step
        fig.box(x + 1, 1, width - 2, 260, "panel", "panel_line", radius=16)
        fig.number(x + 32, 34, i + 1)
        fig.text(x + 56, 40, title, size=17, weight=700)
        fig.text(x + 18, 76, caption, size=14, color="muted")
        if i:
            fig.arrow(x - 41, 131, x - 3, 131)
        fig.box(x + 13, 94, width - 26, 152, radius=10)
    x = 28
    for y, name, default, other in (
        (128, "hidden_size", "64", None),
        (176, "num_heads", "8", "6"),
        (224, "dropout", "0.1", "0.3"),
    ):
        fig.code(x, y, name, size=13)
        fig.code(x + 92, y, default, size=13, color="muted")
        if other:
            fig.chip(x + 119, y, other, size=12)
    x += step
    for y, name, project in (
        (128, "loader", "showcase"),
        (176, "model", "showcase"),
        (224, "task", "study"),
    ):
        fig.code(x, y, name, size=13, weight=700)
        fig.code(x + 149, y, project, size=13, color="muted", anchor="end")
    x += step
    for y, value, valid in (
        (128, "defaults", True),
        (176, "dropout=0.3", True),
        (224, "num_heads=6", False),
    ):
        fig.code(x, y, value, size=13, color="ink" if valid else "bad")
        fig.mark(x + 140, y - 5, valid, radius=10)
    x += step
    for y, value in ((122, "Task("), (212, ")"), (234, ".run()")):
        fig.code(x, y, value, size=13, weight=700)
    for y, value in ((144, "loader=…,"), (166, "model=…,"), (188, "epochs=5,")):
        fig.code(x + 16, y, value, size=13)
    return fig


def resolution(theme):
    """The three steps of ``Registry.build``, with the counts of the example."""
    fig = Figure(960, 232, theme)
    for i, (title, count, unit) in enumerate(
        (
            ("Load", "3", "registrations"),
            ("Derive", "9", "combinations"),
            ("Check", "9", "combinations"),
        )
    ):
        x = i * 218
        fig.box(x + 1, 47, 176, 138, "panel", "panel_line", radius=16)
        fig.number(x + 32, 80, i + 1)
        fig.text(x + 56, 86, title, size=17, weight=700)
        fig.text(x + 18, 141, count, size=32, weight=700, color="accent")
        fig.text(x + 18, 167, unit, size=15, color="muted")
        if i:
            fig.arrow(x - 38, 116, x - 3, 116)
    for y, valid, title, detail in (
        (1, True, "5 valid keys", "ready to construct"),
        (129, False, "4 invalid keys", "each with its reason"),
    ):
        style = {} if valid else {"fill": "bad_fill", "line": "bad", "dashed": True}
        fig.arrow(616, 116, 699, y + 51, "line" if valid else "bad", dashed=not valid)
        fig.box(702, y, 257, 102, **style)
        fig.mark(732, y + 38, valid)
        fig.text(754, y + 44, title, size=17, weight=700)
        fig.text(754, y + 72, detail, size=15, color="muted" if valid else "bad")
    return fig


def commands(theme):
    """The order in which a project uses the four commands."""
    fig = Figure(960, 216, theme)

    def card(x, y, width, title, detail, fill="card", line="card_line"):
        fig.box(x + 1, y, width - 2, 86, fill, line)
        fig.code(x + 18, y + 36, title, size=16, weight=700, color="accent")
        fig.text(x + 18, y + 63, detail, size=14, color="muted")

    card(0, 65, 184, "project/", "keys and components", "panel", "panel_line")
    card(226, 65, 184, "cmn-check", "report the errors")
    card(452, 65, 192, "cmn-build", "list the resolved keys")
    card(716, 1, 244, "cmn-run", "pick keys and run them")
    card(716, 129, 244, "cmn-generate", "write a script that runs them")
    fig.arrow(186, 108, 224, 108)
    fig.arrow(412, 108, 450, 108)
    fig.arrow(646, 108, 714, 44)
    fig.arrow(646, 108, 714, 172)
    return fig


def tutorial(theme):
    """The seven steps, and where the code of each one lives."""
    fig = Figure(960, 150, theme)
    fig.box(1, 1, 814, 148, "panel", "panel_line", radius=16)
    fig.box(829, 1, 130, 148, "panel", "panel_line", radius=16)
    fig.text(24, 32, "One file per step", size=14, color="muted")
    fig.text(894, 32, "A folder", size=14, color="muted", anchor="middle")
    steps = [
        "Configuration",
        "Registration",
        "Variants",
        "Dependencies",
        "Collections",
        "Conditions",
        "A real project",
    ]
    centers = [76 + i * 133 for i in range(6)] + [894]
    fig.add(
        f'<path d="M{centers[0]} 78H{centers[-1]}" '
        f'stroke="{fig.color["line"]}" stroke-width="2"/>'
    )
    for i, (x, step) in enumerate(zip(centers, steps), start=1):
        fig.number(x, 78, i)
        fig.text(x, 121, step, size=15, weight=600, anchor="middle")
    return fig


def pipeline(theme):
    """The benchmark of the text classification example and its dependencies."""
    fig = Figure(960, 366, theme)
    fig.box(1, 126, 310, 114, "panel", "accent", radius=16)
    fig.code(24, 164, "SVCBenchmark", size=17, weight=700)
    fig.chip(24, 194, "benchmark[svc]")
    fig.text(24, 222, "constructs and runs the others", size=14, color="muted")
    for i, (component, key, role) in enumerate(
        (
            ("IMDBLoader", "data_loader[imdb]", "loads the reviews"),
            ("TfIdfProcessor", "processor[tf-idf]", "turns text into features"),
            ("LabelProcessor", "processor[label]", "encodes the labels"),
            ("SVCModel", "model[svc]", "classifies each review"),
        )
    ):
        y = 1 + i * 94
        fig.arrow(313, 183, 437, y + 41)
        fig.box(440, y, 519, 82)
        fig.code(462, y + 34, component, size=16, weight=700)
        fig.text(462, y + 60, role, size=14, color="muted")
        fig.chip(940 - len(key) * 7.8 - 16, y + 46, key)
    return fig


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=True)
    for draw in (reuse, concepts, resolution, commands, tutorial, pipeline):
        for theme in THEMES:
            draw(theme).write(OUTPUT / f"{draw.__name__}-{theme}.svg")
