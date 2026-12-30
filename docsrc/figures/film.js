// The video of the introduction. film.py runs this script inside the page, whose functions
// draw the runs, and records one scene after the other. A scene has one subject and one
// short caption, and the caption comes before the picture moves.
(() => {
const film = document.createElement("div");
film.id = "film";
document.body.append(film);

// Every element is placed by its center, and `go` moves it there from where it was.
function make(kind, content = "", size = []) {
    const node = document.createElement("div");
    node.className = kind;
    node.innerHTML = content;
    if (size[0]) node.style.width = `${size[0]}px`;
    if (size[1]) node.style.height = `${size[1]}px`;
    film.append(node);
    node.at = { x: 960, y: 540, scale: 1, opacity: 0 };
    return node;
}
const pose = ({ x, y, scale, opacity }) => ({ transform: `translate(${x}px, ${y}px) translate(-50%, -50%) scale(${scale})`, opacity });
function go(node, to, duration = 800, delay = 0) {
    const from = pose(node.at);
    Object.assign(node.at, to);
    Object.assign(node.style, pose(node.at));
    node.animate([from, pose(node.at)], { duration, delay, easing: "cubic-bezier(0.45, 0, 0.2, 1)", fill: "backwards" });
}
const put = (node, at) => { Object.assign(node.at, at); Object.assign(node.style, pose(node.at)); };
const fade = (nodes, opacity = 0, duration = 500) => [nodes].flat().forEach((node) => go(node, { opacity }, duration));

const dusk = make("night");
let caption;
function say(text, y = 150) {
    if (caption) fade(caption, 0, 300);
    caption = make("caption", text);
    put(caption, { y: y + 10 });
    go(caption, { y, opacity: 1 }, 500, 250);
}
function night(on) {
    film.classList.toggle("dark", on);
    go(dusk, { opacity: on ? 1 : 0 }, 1000);
}

// The runs, in the order of the page. Their gap stays hidden until it matters.
function cast(project, base) {
    return combine(base).map((run) => {
        const node = make("", tile(run, { project, tag: "div", state: isRejected(run) ? "no" : "done" }));
        node.run = run;
        put(node, { scale: 1 });
        return node;
    });
}
const part = (node, selector, opacity, duration = 400, delay = 0) => {
    const target = node.querySelector(selector);
    if (!target) return;
    target.animate([{ opacity: getComputedStyle(target).opacity }, { opacity }], { duration, delay, fill: "backwards" });
    target.style.opacity = opacity;
};
const runs = cast("cats", shipped());
runs.forEach((node) => {
    ["cuts", "rest"].forEach((name) => { const line = node.querySelector(`.${name}`); if (line) line.style.opacity = name === "cuts" ? 1 : 0; });
});
const pick = (image, patch, channels) => runs.find(({ run }) => run[0] === image && run[1] === patch && run[2] === channels);
const first = runs[0], failed = runs[crash], late = runs.slice(crash + 1);
const spot = (i) => ({ x: 310 + (i % 6) * 260, y: 500 + Math.floor(i / 6) * 290, scale: 1.1 });
const notes = [];
function note(text, x, y, delay = 0) {
    const node = make("note", text);
    put(node, { x, y });
    go(node, { opacity: 1 }, 500, delay);
    notes.push(node);
}
const clear = () => fade(notes.splice(0), 0, 300);

const clock = make("clock-face", "22:00");
put(clock, { y: 190 });
function hour(h) {
    clock.textContent = `${String((22 + h) % 24).padStart(2, "0")}:00`;
    runs.forEach((node, i) => {
        if (i === h - 1) { part(node, ".badge", 1, 200); go(node, { scale: 1.1, opacity: 1 }, 250); }
        if (i === h) go(node, { scale: 1.28, opacity: 1 }, 250);
    });
}

// The configuration, whose lines are those of the shipped file.
const lines = Object.entries(shipped()).map(([name, [value, ...others]], i) => {
    const more = `, variants=[${others.join(", ")}]`;
    const node = make("code", `${name}: int = Param(${paint(String(value))}<span class="more">${paint(more)}</span>)`);
    node.style.transformOrigin = "0 50%";
    node.more = node.querySelector(".more");
    node.length = more.length;
    node.more.style.width = "0";
    node.at.y = 430 + i * 90;
    return node;
});
const rule = ["@condition", "def patches_cover_image(self) -> bool:", "    return self.image_size % self.patch_size == 0"].map((line, i) => {
    const node = make("code", paint(line));
    node.at.y = 750 + i * 84;
    return node;
});
// Code lines share their left side, so each is placed by its own width.
const LEFT = 330;
function write(node, delay) {
    const width = node.offsetWidth;
    put(node, { x: LEFT + width / 2 });
    go(node, { opacity: 1 }, 500, delay);
}
function extend(node, delay) {
    const width = node.length * 27.6;
    node.more.animate([{ width: "0px" }, { width: `${width}px` }], { duration: 600, delay, easing: "ease-out", fill: "backwards" });
    node.more.style.width = `${width}px`;
    const from = pose(node.at);
    put(node, { x: node.at.x + width / 2 });
    node.animate([from, pose(node.at)], { duration: 600, delay, easing: "ease-out", fill: "backwards" });
}

// The nest: a run of the model splits in two at each level, below the run it comes from.
const boxes = [["Experiment", 1080, 790, 635], ["Trainer", 980, 530, 615], ["Model", 880, 270, 595]].map(([name, width, height, y]) => {
    const node = make("box", `<b>${name}</b>`, [width, height]);
    put(node, { y });
    return node;
}).reverse();
const ROWS = [665, 805, 955];
const squares = [1, 2, 4].map((split, level) => runs.flatMap((node, i) => Array.from({ length: split }, (_, k) => {
    const slot = 760 / runs.length / split, size = Math.min(slot * 0.82, 46);
    const square = make(`square${isRejected(node.run) ? " no" : ""}`, "", [size, 46]);
    put(square, { x: 580 + (i * split + k + 0.5) * slot, y: ROWS[level] });
    square.origin = 580 + (i + 0.5) * (760 / runs.length);
    return square;
})));
function nestIn(level) {
    go(boxes[level], { opacity: 1 }, 700);
    squares[level].forEach((square, i) => {
        const { x, y } = square.at;
        if (level) put(square, { x: square.origin, y: ROWS[level - 1] });
        go(square, { x, y, opacity: 1 }, 800, 600 + i * 8);
    });
}

// The second team, whose runs come from the key.
const key = make("key", "vision:model");
const change = make("chip", "patch size + 48");
const team = cast("leaves", { ...shipped(), patch_size: [...shipped().patch_size, 48] });
const own = team.filter(({ run }) => run[1] !== 48);
const leaf = team[0];
team.forEach((node) => { const rest = node.querySelector(".rest"); if (rest) rest.style.opacity = 1; });
function seat(nodes, columns, scale, delay) {
    const gap = 1560 / columns;
    nodes.forEach((node, i) => {
        const to = { x: 180 + gap * (i % columns + 0.5), y: 580 + Math.floor(i / columns) * 270, scale, opacity: 1 };
        if (!node.at.opacity) put(node, { ...to, scale: 0.2, opacity: 0 });
        go(node, to, 800, delay + i * 40);
        part(node, ".badge", 1, 300, delay + 900 + i * 60);
    });
}

const logo = make("", '<img src="../_static/logo.svg" alt="" style="display: block; width: 900px">');
const install = make("note", "pip install cinnamon-core");

// Each scene: what happens, and how many seconds it stays.
const STORY = [
    [() => say("You train a model to recognize cats."), 1.3],
    [() => { first.querySelector(".cuts").style.opacity = 0; put(first, { y: 620, scale: 3 }); go(first, { scale: 3.2, opacity: 1 }, 900); }, 2.4],
    [() => say("It reads each image in square patches."), 1.5],
    [() => {
        const cuts = first.querySelector(".cuts");
        cuts.setAttribute("pathLength", 1);
        cuts.style.opacity = 1;
        cuts.style.strokeDasharray = 1;
        cuts.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 1600, easing: "ease-in-out" });
    }, 3],
    [() => say("Which patch size is best?"), 1.5],
    [() => {
        [16, 24, 32].forEach((patch, i) => {
            const node = pick(96, patch, 3);
            if (node !== first) put(node, { ...first.at, opacity: 1 });
        });
        [16, 24, 32].forEach((patch, i) => {
            go(pick(96, patch, 3), { x: 400 + i * 560, y: 580, scale: 2.2 }, 1000);
            note(`${patch} pixels`, 400 + i * 560, 870, 800);
        });
    }, 3],
    [() => { clear(); say("Which image size?"); }, 1.5],
    [() => {
        [16, 24, 32].forEach((patch, i) => {
            const large = pick(96, patch, 3), small = pick(64, patch, 3), x = 640 + i * 380;
            put(small, { ...large.at });
            go(large, { x, y: 440, scale: 1.55 }, 1000);
            go(small, { x, y: 810, scale: 1.55, opacity: 1 }, 1000);
        });
        note("96 pixels", 310, 440, 800);
        note("64 pixels", 310, 810, 800);
    }, 3],
    [() => { clear(); say("Color or gray?"); }, 1.5],
    [() => runs.forEach((node, i) => {
        if (node.run[2] === 1) put(node, { ...pick(node.run[0], node.run[1], 3).at, opacity: 0 });
    }), 0.04],
    [() => runs.forEach((node, i) => go(node, { ...spot(i), opacity: 1 }, 1000)), 2.4],
    [() => say(`That makes ${runs.length} runs.`), 2.4],

    [() => { night(true); say("You start them all, and go to sleep."); runs.forEach((node) => { node.firstChild.classList.add("dark-tile"); go(node, { opacity: 0.4 }, 1000); }); }, 2.8],
    [() => { fade(caption, 0, 400); go(clock, { opacity: 1 }, 600, 300); }, 1.2],
    ...Array.from({ length: crash + 1 }, (_, h) => [() => hour(h), 0.5]),
    [() => {
        part(failed, ".badge", 1, 200);
        failed.animate([0, -14, 14, -14, 14, 0].map((shift) => ({ translate: `${shift}px 0` })), { duration: 500 });
    }, 1],
    [() => {
        fade([clock, ...runs.filter((node) => node !== failed)], 0, 700);
        go(failed, { x: 960, y: 620, scale: 3.2 }, 1100);
        say(`Run ${crash + 1} crashes.`);
    }, 2.4],
    [() => { say("Its patches do not fit the image."); part(failed, ".rest", 1, 800, 700); }, 3.4],
    [() => {
        say(`The last ${late.length} runs never start.`);
        runs.forEach((node, i) => go(node, { ...spot(i), opacity: late.includes(node) ? 1 : node === failed ? 0.5 : 0.18 }, 1000));
    }, 3.2],

    [() => { fade([...runs, caption]); night(false); go(logo, { y: 500, opacity: 1 }, 900, 700); }, 2],
    [() => { note("finds this before you start", 960, 680); notes[0].style.font = "800 60px/1 Nunito"; }, 2.8],

    [() => { clear(); fade(logo); say("Write down each setting once."); }, 1.6],
    [() => lines.forEach((node, i) => write(node, i * 600)), 3],
    [() => say("Add the other values to try."), 1.5],
    [() => lines.forEach((node, i) => extend(node, i * 700)), 3.4],
    [() => { say("Add the rule: patches must cover the image."); fade(lines, 0.3); }, 1.5],
    [() => rule.forEach((node, i) => write(node, i * 300)), 3.8],

    [() => {
        fade([...lines, ...rule]);
        say("Cinnamon checks every run.");
        runs.forEach((node, i) => { node.firstChild.classList.remove("dark-tile"); part(node, ".badge", 0, 1); part(node, ".rest", 0, 1); put(node, { ...spot(i), opacity: 0 }); go(node, { opacity: 1 }, 700, 500); });
    }, 2],
    [() => runs.forEach((node, i) => { part(node, ".badge", 1, 200, i * 130); part(node, ".rest", 1, 200, i * 130); }), 2.6],
    [() => {
        const bad = runs.filter((node) => isRejected(node.run)), good = runs.filter((node) => !isRejected(node.run));
        say(`${good.length} are ready. ${bad.length} are rejected before training.`);
        good.forEach((node, i) => go(node, { x: 360 + (i % 5) * 220, y: 500 + Math.floor(i / 5) * 270, scale: 0.95 }, 1000, 500));
        bad.forEach((node, i) => go(node, { x: 1610, y: 500 + i * 270, scale: 0.95 }, 1000, 500));
    }, 4],

    [() => { fade(runs); say("A configuration can hold another one."); }, 2],
    [() => nestIn(0), 2.4],
    [() => say("A trainer holds the model."), 1.3],
    [() => nestIn(1), 2.8],
    [() => say("An experiment holds the trainer."), 1.3],
    [() => nestIn(2), 3],
    [() => { say("One rule protects every level."); fade(squares.flat().filter((square) => !square.matches(".no")), 0.15, 800); }, 3.4],

    [() => { fade([...boxes, ...squares.flat()]); say("Another team studies leaves."); }, 1.5],
    [() => { put(leaf, { y: 620, scale: 3 }); leaf.querySelector(".cuts").style.opacity = 0; go(leaf, { scale: 3.2, opacity: 1 }, 900); }, 2.2],
    [() => { fade(leaf); say("They want to use your model."); }, 1.7],
    [() => { put(key, { y: 580, scale: 1.2 }); go(key, { scale: 1.4, opacity: 1 }, 700); }, 1.4],
    [() => say("They only need its key."), 2.8],
    [() => { say("The key brings every run, and the rule."); go(key, { y: 330, scale: 0.8 }, 900, 500); }, 1.8],
    [() => { leaf.querySelector(".cuts").style.opacity = 1; seat(own, 6, 1.05, 0); }, 4],
    [() => { say("You add a value once."); go(key, { x: 690 }, 700, 500); put(change, { x: 1250, y: 330 }); go(change, { opacity: 1 }, 600, 900); }, 2.8],
    [() => { say("Their runs follow."); seat(team, 8, 0.85, 700); }, 4.6],

    [() => { fade([key, change, caption, ...team]); go(logo, { y: 380, opacity: 1 }, 800, 500); }, 1.5],
    [() => say("Know which runs will fail before you start them.", 620), 1.6],
    [() => { put(install, { y: 790 }); go(install, { opacity: 1 }, 600); }, 3.4],
];
window.scenes = STORY.length;
window.play = (i) => { STORY[i][0](); return STORY[i][1]; };
})();
