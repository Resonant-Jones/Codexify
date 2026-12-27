"""KM-02C. Run from the repository root after the isolated Vite build.

Use --capture to refresh the lossless screenshots. From an unchanged KM-02B
checkout with its own lab build, --baseline prints the frozen pixel hashes.
"""
import argparse
import hashlib
import importlib.util
import io
import shutil
import subprocess
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PIN = "9f0ab76c983379ba7801ced0b2289e80ab986f19"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("km02b", HERE.parent / "km-02b/qualify.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
fixtures = prior.old
SIZES = (prior.DESKTOP, prior.NARROW)
THEMES = ("Dark", "Light")
PRESETS = {"Balanced": 32, "Clear lens": 0, "Prismatic": 32, "Smoked": 79, "Tilt study": 15,
           "Flat control": 0, "Bend only": 0, "Dispersion only": 0, "Light only": 0}
TINTS = {"Neutral / clear": None, "Graphite smoke": (32, 39, 53),
         "White frost": (255, 255, 255), "Warm tint": (255, 210, 161)}


def pixels(data):
    return Image.open(io.BytesIO(data)).convert("RGB")


class Glass(prior.Workshop):
    """Reuse the frozen file fixtures, GL probes, geometry and keyboard checks.

    KM-02A's constructor assumes exactly 13 sliders and nine presets.
    Check this revision's own controls while keeping the monitors intact.
    """
    def __init__(self, browser, url, capture, fallback=False, baseline=False):
        self.save_images, self.origin = capture, url
        self.capture = False  # Never update KM-02A screenshots through inherited methods.
        self.failures, self.requests, self.choosers = [], [], []
        self.colors = self.originals = self.max_error = self.centers = 0
        self.dpr = 1 if fallback else 2
        self.status = "CSS fallback" if fallback else "WebGL 2"
        p = self.page = browser.new_page(viewport=dict(zip(("width", "height"), SIZES[0])),
                                        device_scale_factor=self.dpr, reduced_motion="reduce")
        p.set_default_timeout(12000)
        p.on("filechooser", lambda picker: self.choosers.append(picker))
        p.add_init_script("(" + fixtures.MONITOR + ")()")
        p.on("request", lambda r: self.requests.append((r.method, r.url)) if r.url.startswith("http") else None)
        for event in ("pageerror", "download", "websocket", "requestfailed"):
            p.on(event, lambda _, name=event: self.failures.append(name))
        p.on("console", lambda msg: self.failures.append(msg.text[:100])
             if msg.type == "error" or "private-fixture" in msg.text else None)
        p.goto(url, wait_until="networkidle")
        self.ready(self.status)
        self.initial = set(self.requests)
        assert p.get_by_role("slider").count() == (13 if baseline else 14)
        names = p.get_by_label("Material preset").locator("option").all_text_contents()
        assert set(names) == (set(PRESETS) if baseline else {*PRESETS, "Crystal Clear"})
        if not fallback:
            p.evaluate(prior.PROBE)

    def settle(self):
        p = self.page
        p.mouse.move(1, 1)
        p.evaluate("document.activeElement.blur(); scrollTo(0,0)")
        self.ready()

    def stage(self):
        self.settle()
        return pixels(self.page.locator(".km-stage").screenshot(scale="device"))

    def save(self, name, full=False):
        if not self.save_images:
            return
        self.settle()
        image = pixels(self.page.screenshot(full_page=True, scale="css")) if full else self.stage()
        output = HERE / "captures" / (name + ".webp")
        image.save(output, lossless=True)
        with Image.open(output) as stored:
            assert stored.convert("RGB").tobytes() == image.tobytes()

    def legacy(self, baseline):
        p = self.page
        self.click("Workspace", "Interference")
        self.ready("WebGL 2")
        table = ["viewport\tpolarity\tpreset\tsmoke\traster\tsha256_rgb"]
        for width, height in SIZES:
            self.size((width, height))
            for theme in THEMES:
                self.click(theme)
                for preset, opacity in PRESETS.items():
                    self.preset(preset)
                    if baseline:
                        assert p.get_by_label("Smoke", exact=True).input_value() == str(opacity)
                    else:
                        self.check_controls("Graphite smoke", opacity, 66)
                    if (width, height) == SIZES[0] and theme == "Dark" and preset == "Balanced":
                        self.save("balanced", full=True)
                    image = self.stage()
                    digest = hashlib.sha256(image.tobytes()).hexdigest()
                    table.append(f"{width}x{height}\t{theme}\t{preset}\t{opacity}\t"
                                 f"{image.width}x{image.height}\t{digest}")
        if baseline:
            print("\n".join(table))
            p.close()
            return
        pinned = (HERE / "baseline.tsv").read_text().splitlines()
        assert len(table) == len(pinned) == 37
        differences = [line for line, saved in zip(table, pinned) if line != saved]
        assert not differences, differences[:3]
        print("PASS all 36 legacy workspace RGB hashes equal KM-02B")
        self.size(SIZES[0])
        self.click("Reset")
        self.ready("WebGL 2")

    def check_controls(self, tint, opacity, backing):
        p = self.page
        assert p.get_by_label("Tint character").input_value() == tint
        assert p.get_by_label("Tint opacity", exact=True).input_value() == str(opacity)
        assert p.get_by_label("Readability backing").input_value() == str(backing)

    def tint(self, name):
        self.page.get_by_label("Tint character").select_option(name)

    def solid_image(self, level):
        p = self.page
        data = io.BytesIO()
        Image.new("RGB", (512, 512), (level,) * 3).save(data, "PNG")
        previous = p.locator(".km-scenes button span").last.evaluate("e=>e.style.backgroundImage")
        before = len(self.requests)
        p.locator("input[type=file]").set_input_files(dict(
            name="private-fixture.png", mimeType="image/png", buffer=data.getvalue()))
        p.wait_for_function("""prev=>{
          const b=document.querySelector('.km-scenes button:last-child');
          return b.textContent==='Custom' && b.ariaPressed==='true' &&
                 b.firstElementChild.style.backgroundImage !== prev
        }""", arg=previous)
        self.ready(self.status)
        assert len(self.requests) == before
        assert "private-fixture" not in p.content()

    def no_ink(self):
        # Diagnostic only, never used for saved screenshots. Leave all material
        # layers, backgrounds, pseudo-elements, filters and shadows in place.
        tag = self.page.add_style_tag(content="""
          .km-experiment :is(.km-glyph, .km-content, .km-content *) {color:transparent !important}
        """)
        try:
            return self.stage()
        finally:
            tag.evaluate("e=>e.remove()")

    def regions(self, inset=0):
        # Distances are in backing pixels of the stage screenshot. Inset 36%
        # is beyond the 48/152 shoulder and the narrower light lobe.
        rects = self.page.locator("[data-glass=true]").evaluate_all("""els=>{
          const stage=document.querySelector('.km-stage').getBoundingClientRect();
          return els.map(e=>{
            const b=e.getBoundingClientRect();
            return [e.dataset.surface,b.left-stage.left,b.top-stage.top,b.width,b.height];
          });
        }""")
        boxes = []
        for name, x, y, w, h in rects:
            margin = h * inset
            rect = tuple(round(v*self.dpr) for v in (x+margin, y+margin, x+w-margin, y+h-margin))
            boxes.append((name, rect))
        return boxes

    def clear_matrix(self, fallback=False):
        p = self.page
        self.click("Reset")
        self.preset("Crystal Clear")
        self.check_controls("Neutral / clear", 0, 0)
        tests = panes = flat_pixels = 0
        for background, level in (("black", 0), ("white", 255), ("detail", None)):
            if level is None:
                self.click("Interference")
                self.ready(self.status)
            else:
                self.solid_image(level)
            for size in SIZES:
                self.size(size)
                for name, count in prior.KINDS.items():
                    self.click(name)
                    toggle = "Text" if name == "Chat composer" else "Content"
                    reference = None
                    for theme in THEMES:
                        self.click(theme)
                        self.ready(self.status)
                        self.check_controls("Neutral / clear", 0, 0)
                        if not fallback:
                            self.inspect(count, 48, 24)
                        regions = self.regions(.36)
                        assert len(regions) == count
                        if name == "Workspace" and size == SIZES[0] and not fallback:
                            self.save(background+"-"+theme.lower(), full=level is None)
                        # First keep the content mounted, suppressing ONLY ink,
                        # then use the real Content toggle to hide the labels.
                        mounted = self.no_ink()
                        self.click(toggle)
                        bare = self.stage()
                        delta = ImageChops.difference(mounted, bare)
                        assert not delta.getbbox(), (background, size, name, theme, delta.getbbox(), delta.getextrema())
                        if reference:
                            assert reference.tobytes() == bare.tobytes(), (size, name, background, "theme cast")
                        reference = bare
                        if level is not None:
                            for shape, rect in regions:
                                patch = bare.crop(rect)
                                assert patch.getextrema() == ((level, level),)*3, (theme, shape, rect, patch.getextrema())
                                flat_pixels += patch.width * patch.height
                        self.click(toggle)
                        tests += 1
                        panes += count
            print(self.status, background, "cumulative cases", tests, "panes", panes, "flat pixels", flat_pixels)
        assert (tests, panes) == (60, 156)
        self.size(SIZES[0])
        self.click("Reset")
        self.ready(self.status)

    def layers(self, fallback):
        p = self.page
        self.click("Workspace", "Interference", "Content")
        self.preset("Crystal Clear")
        for size in SIZES:
            self.size(size)
            self.ready(self.status)
            original = self.stage()
            geometry = p.evaluate(prior.GEOMETRY)
            before = p.evaluate("[audit.uploads,audit.draws]")
            for tint, rgb in TINTS.items():
                self.tint(tint)
                self.check_controls(tint, 0, 0)
                assert self.stage().tobytes() == original.tobytes()
                self.slider("Tint opacity", 100)
                self.check_controls(tint, 100, 0)
                image = self.stage()
                if rgb:
                    for shape, rect in self.regions(.36):
                        assert image.crop(rect).getextrema() == tuple((c, c) for c in rgb), (shape, rgb)
                else:
                    assert image.tobytes() == original.tobytes()
                self.click("Light")
                assert image.tobytes() == self.stage().tobytes(), (tint, "theme")
                self.click("Dark")
                self.slider("Tint opacity", 0)
            self.tint("Warm tint")
            self.slider("Tint opacity", 35)
            tinted = self.stage()
            assert tinted.tobytes() != original.tobytes()
            self.click("Light")
            assert self.stage().tobytes() == tinted.tobytes()
            self.click("Dark", "Content")
            self.slider("Tint opacity", 0)
            self.preset("Crystal Clear")
            self.slider("Readability backing", 100)
            for theme, paper in (("Light", (255, 255, 255)), ("Dark", (14, 18, 32))):
                self.click(theme)
                self.check_controls("Neutral / clear", 0, 100)
                # Foreground stays mounted. Composer core reaches the actual
                # paper color. Each compact wash changes its own center.
                backed = self.no_ink()
                for shape, rect in self.regions(.36):
                    patch = backed.crop(rect)
                    if shape == "composer":
                        assert patch.getextrema() == tuple((c, c) for c in paper)
                    elif shape in ("icon", "pill"):
                        assert patch.tobytes() != original.crop(rect).tobytes()
                self.click("Content")
                assert self.stage().tobytes() == original.tobytes()
                self.click("Content")
            self.slider("Readability backing", 0)
            self.click("Content")
            assert p.evaluate(prior.GEOMETRY) == geometry
            assert p.evaluate("[audit.uploads,audit.draws]") == before
            print("PASS", size, "tints, 0/100 backing, fixed targets, no extra texture uploads or draws")
        self.size(SIZES[0])
        # Chromium dispatches a resize for full-page screenshots. Take those
        # after the upload/draw observations, leaving the counters untouched.
        if self.save_images and not fallback:
            self.click("Content")
            self.tint("Warm tint")
            self.slider("Tint opacity", 35)
            self.save("tint", full=True)
            self.preset("Crystal Clear")
            self.slider("Readability backing", 100)
            self.save("backing", full=True)
        self.click("Reset")
        self.ready(self.status)

    def optics(self):
        p = self.page
        self.click("Workspace", "Interference", "Content")
        self.preset("Crystal Clear")
        for size in SIZES:
            self.size(size)
            both = self.stage()
            self.slider("Intensity", 0)
            bend = self.stage()
            self.slider("Bend", 0)
            flat = self.stage()
            self.slider("Intensity", 95)
            light = self.stage()
            for label, image in (("bend", bend), ("light", light), ("both", both)):
                diff = ImageChops.difference(image, flat)
                peaks = []
                for (shape, bounds), (_, core) in zip(self.regions(), self.regions(.36)):
                    peak = max(hi for lo, hi in diff.crop(bounds).getextrema())
                    assert peak >= 8, (shape, label, peak)
                    assert not diff.crop(core).getbbox(), (shape, label, "center changed")
                    peaks.append(peak)
                print("PASS", size, "peak channel changes vs flat", label, peaks)
            self.slider("Bend", 20)
            self.slider("Dispersion", 4)
            assert self.stage().tobytes() != both.tobytes()
            self.slider("Dispersion", 0)
            self.slider("Shadow", 75)
            assert self.stage().tobytes() != both.tobytes()
            self.slider("Shadow", 0)
            assert self.stage().tobytes() == both.tobytes()
            self.check_controls("Neutral / clear", 0, 0)
        self.size(SIZES[0])
        self.click("Reset")
        self.ready("WebGL 2")

    def interaction_cues(self):
        p = self.page
        self.click("Workspace", "Grid")
        self.preset("Crystal Clear")
        geometry = p.evaluate(prior.GEOMETRY)
        for sample in ("Guardian sample", "Add sample", "Focus sample"):
            button = p.get_by_role("button", name=sample, exact=True)
            p.mouse.move(1, 1)
            cue = "e=>getComputedStyle(e,'::after').boxShadow"
            resting = button.evaluate(cue)
            button.hover()
            hovered = button.evaluate(cue)
            p.mouse.down()
            pressed = button.evaluate(cue)
            assert p.evaluate(prior.GEOMETRY) == geometry
            p.mouse.up()
            assert len({resting, hovered, pressed}) == 3
            assert button.get_attribute("aria-pressed") == "true"
            assert button.locator(".km-badge").is_visible()
            p.keyboard.press("Tab")
            p.keyboard.press("Shift+Tab")
            assert button.evaluate("""e=>e.matches(':focus-visible') &&
                getComputedStyle(e).outlineStyle==='solid' && getComputedStyle(e).boxShadow!=='none'""")
            assert button.locator(".km-badge").is_visible()
            p.keyboard.press("Space")
            assert button.get_attribute("aria-pressed") == "false"
            assert p.evaluate(prior.GEOMETRY) == geometry
        self.state("Disabled")
        assert p.locator(".km-experiment .km-hit:disabled").count() == 4
        self.state("Live")
        self.click("Control pill")
        self.state("All states")
        self.save("states")
        self.click("Workspace")
        for name in prior.MASKS:
            box = p.get_by_label(name+" glass")
            box.uncheck()
            assert len(self.regions()) == 6-prior.MASKS[name]
            self.check_controls("Neutral / clear", 0, 0)
            box.check()
        self.click("Reset")
        self.ready(self.status)
        print("PASS hover, press, selection, real keyboard focus and disabled controls")

    def overrides(self, fallback):
        p = self.page
        self.click("Workspace")
        self.preset("Crystal Clear")
        self.upload("portrait", method="drop")
        self.fit("Cover", 50, 30)
        if fallback:
            self.save("fallback", full=True)
            assert p.get_by_label("Bend", exact=True).is_disabled()
            assert p.get_by_label("Tint character").is_enabled()
            self.check_controls("Neutral / clear", 0, 0)
            p.get_by_label("Rendering").select_option("No WebGL")
            self.ready("CSS fallback")
            assert p.locator("canvas").count() == 0 and p.evaluate("audit.draws===0")
            p.get_by_label("Rendering").select_option("Automatic")
        else:
            self.size(SIZES[1])
            self.save("narrow", full=True)
            self.size(SIZES[0])
            self.click("Compare")
            self.wait_original(2)
            reference = p.locator(".km-scene[data-render=Reference]")
            self.settle()
            original = pixels(reference.screenshot())
            self.tint("Warm tint")
            self.slider("Tint opacity", 80)
            self.slider("Readability backing", 80)
            self.settle()
            assert pixels(reference.screenshot()).tobytes() == original.tobytes()
            self.preset("Crystal Clear")
        client = p.context.new_cdp_session(p)
        client.send("Emulation.setEmulatedMedia", {"features": [
            {"name": "prefers-reduced-transparency", "value": "reduce"},
            {"name": "prefers-reduced-motion", "value": "reduce"}]})
        self.ready("Reduced transparency")
        if not fallback:
            p.frame_locator("iframe").locator('.km-pane[data-solid="true"]').wait_for()
            self.save("reduced", full=True)
        assert all(frame.locator("canvas").count() == 0 for frame in p.frames)
        assert p.locator('[data-surface][data-solid=true]').count() == (6 if fallback else 12)
        assert p.evaluate("audit.urls.length===1 && audit.textures===audit.deleted")
        for label in ("Rendering", "Tint character", "Tint opacity", "Readability backing"):
            assert p.get_by_label(label, exact=True).is_disabled()
        assert p.evaluate("document.getAnimations().length===0")
        client.send("Emulation.setEmulatedMedia", {"features": []})
        self.ready(self.status)
        self.check_controls("Neutral / clear", 0, 0)
        if not fallback:
            self.wait_original(2)
            self.inspect(6, 48, 24)
        self.click("Reset")
        self.ready(self.status)
        assert p.evaluate("audit.urls.length===0 && audit.created===audit.revoked")
        print("PASS reduced transparency, cleanup and restoration", self.status)

    def qualify(self, fallback):
        self.clear_matrix(fallback)
        self.layers(fallback)
        self.interaction_cues()
        self.overrides(fallback)
        if not fallback:
            self.optics()
            # Unchanged KM-02A personal wallpaper trial and KM-02B geometric
            # readbacks and bidirectional keyboard traversal, without writes.
            self.interactions()
            self.alignment()
            self.keyboard_b()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--baseline", action="store_true")
    modes.add_argument("--capture", action="store_true")
    options = parser.parse_args()
    if options.baseline:
        assert subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == PIN
        subprocess.run(["git", "diff", "--exit-code", PIN, "--", "frontend/src/dev/kinetic-materials"], check=True)
    if options.capture:
        (HERE / "captures").mkdir(exist_ok=True)
    assert (fixtures.DIST / "index.html").is_file()
    handler = partial(fixtures.Server, directory=str(fixtures.DIST))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        with sync_playwright() as pw:
            for fallback in (False, True):
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True,
                                             args=["--disable-webgl"] if fallback else [])
                run = Glass(browser, url, options.capture, fallback, options.baseline)
                if not fallback:
                    run.legacy(options.baseline)
                if options.baseline:
                    browser.close()
                    break
                print("Chromium", browser.version, run.status, "DPR", run.dpr)
                run.qualify(fallback)
                run.check_privacy()
                browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
