"""KM-04A. Build the isolated Vite target first. No operator files are read.

python3 -Bu docs/experiments/km-04a/qualify.py [--capture /path/outside/checkout]
The optional directory receives lossless browser captures and measured JSON.
"""
import argparse
import hashlib
import importlib.metadata
import io
import json
import math
import platform
import shutil
import statistics
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright

DIST = Path("frontend/src/dev/kinetic-materials/dist").resolve()
DESKTOP = {"width": 1440, "height": 900}
PHOTOS = {
    "china.jpg": "8378025ad2519d649d02e32bd98990db4ab572357d9f09841c2fbfbb4fefad29",
    "flower.jpg": "a77f6ec41e353afdf8bdff2ea981b2955535d8d83294f8cfa49cf4e423dd5638",
}
RECIPE = [8, 44, 7, 34, 2.9, 1.3, 48, 292, 95, 14, 21, 100, 0, 0]

# Read the real uniforms, resources, readbacks and draws. The timing path
# synchronizes only after the sixth draw. No shader or timing API is replaced.
PROBE = r"""(() => {
 const a=window.audit={reads:0,writes:0,created:0,revoked:0,uploads:0,textures:0,deleted:0,
    programs:0,freed:0,draws:0,frames:[],timed:false,blocked:false};
 const watch=(object,key,fn)=>{
   const orig=object[key];
   object[key]=function(...args){
     const result=orig.apply(this,args);
     fn(this,result,...args);
     return result;
   };
 };
 const write=()=>a.writes++;
 watch(Storage.prototype,'setItem',write);
 watch(IDBFactory.prototype,'open',write);
 watch(Navigator.prototype,'sendBeacon',write);
 watch(URL,'createObjectURL',()=>a.created++);
 watch(URL,'revokeObjectURL',()=>a.revoked++);
 const ctx=CanvasRenderingContext2D.prototype, read=ctx.getImageData;
 ctx.getImageData=function(...args){
   if(this.canvas.width===64 && this.canvas.height===64){
     a.reads++;
     if(a.blocked)throw new DOMException('unavailable','SecurityError');
   }
   return read.apply(this,args);
 };
 const gl=WebGL2RenderingContext.prototype, names=new WeakMap(), light={};
 const work=g=>g.canvas.classList.contains('km-optics');
 for(const [fn,name] of Object.entries({
     createTexture:'textures',deleteTexture:'deleted',texImage2D:'uploads',
     createProgram:'programs',deleteProgram:'freed'
 }))watch(gl,fn,g=>{if(work(g))a[name]++});
 watch(gl,'getUniformLocation',(g,loc,program,name)=>{if(loc)names.set(loc,name)});
 for(const f of ['uniform1f','uniform2f','uniform3f']){
   watch(gl,f,(g,_,loc,...values)=>{if(work(g))light[names.get(loc)]=values});
 }
 const draw=gl.drawArrays, pixel=new Uint8Array(4);
 let frame;
 watch(gl,'clear',g=>{
   if(!work(g))return;
   frame={time:performance.now(),passes:[]};
   a.frames.push(frame);
 });
 gl.drawArrays=function(...args){
   if(!work(this))return draw.apply(this,args);
   if(!frame.passes.length)frame.start=performance.now();
   const value=draw.apply(this,args);
   a.draws++;
   frame.passes.push({...light});
   if(a.timed && frame.passes.length===6){
     this.readPixels(0,0,1,1,this.RGBA,this.UNSIGNED_BYTE,pixel);
     frame.cost=performance.now()-frame.start;
   }
   return value;
 };
})()"""

STATE = """() => {
 const stage=document.querySelector('.km-experiment'), rect=stage.getBoundingClientRect();
 const result=Object.fromEntries(Array.from(document.querySelectorAll('.km-meter dl div'),
   e=>[e.firstChild.textContent,e.lastChild.textContent]));
 const transform=document.querySelector('.km-vector')?.getAttribute('transform');
 const vars=stage.style;
 return {direction:transform?Number(transform.slice(7,-1)):null,
   confidence:parseFloat(result.Confidence),strength:parseFloat(result.Strength),
   ambient:parseFloat(result.Ambient),color:result['Light color'],
   cue:document.querySelector('.km-cue').textContent,
   ms:Number(document.querySelector('.km-meter').dataset.analysisMs),
   shadow:vars.getPropertyValue('--shadow'),tint:vars.getPropertyValue('--tint'),
   backing:vars.getPropertyValue('--backing'),
   recipe:Array.from(document.querySelectorAll('.km-section input'),e=>Number(e.value)),
   geometry:Array.from(stage.querySelectorAll('[data-surface],button,textarea,.km-glyph'),e=>{
     const b=e.getBoundingClientRect();
     return [b.x-rect.x,b.y-rect.y,b.width,b.height];
   }),
   size:[rect.width,rect.height], light:audit.frames.at(-1)?.passes||[],
   reads:audit.reads, draws:audit.draws, uploads:audit.uploads};
}"""


def png(image):
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def corpus(w, h):
    # Center displacement in CSS pixels. Ellipses occupy the same fraction of
    # each scene and have an unambiguous physical bearing despite the aspect.
    def field(points, color=(255, 255, 255), radius=.17):
        image = Image.new("RGB", (w, h), (12, 16, 23))
        g = ImageDraw.Draw(image)
        for dx, dy in points:
            x, y = w / 2 + dx * h, h / 2 + dy * h
            g.ellipse((x - radius*w, y - radius*h, x + radius*w, y + radius*h), fill=color)
        return png(image)

    right = [(.28, -.28)]
    for name, pts, expected in [
        ("upper-left", [(-.28, -.28)], 225), ("upper-right", right, 315),
        ("wrap-start", [(.49, -.16)], 342), ("wrap-end", [(.49, .16)], 18),
    ]:
        yield name, field(pts), expected
    for name, color in [("warm", (255, 163, 68)), ("cool", (68, 174, 255))]:
        yield name, field(right, color), 315
    for name, expected in [("gradient-right", 0), ("gradient-left", 180)]:
        image = Image.new("RGB", (w, h))
        g = ImageDraw.Draw(image)
        for x in range(w):
            level = round(255 * x / (w - 1))
            g.line((x, 0, x, h), fill=(level if not expected else 255 - level,)*3)
        yield name, png(image), expected
    for name, color in [("white", "white"), ("black", "black"), ("saturated", "#ff0099")]:
        yield name, png(Image.new("RGB", (w, h), color)), None
    yield "diffuse", field([(0, 0)], radius=.34), None
    yield "opposing", field([(-.49, 0), (.49, 0)]), None
    yield "tiny", field(right, radius=.018), None
    yield "dim", field(right, color=(32, 34, 36)), None
    yield "competing", field([(-.5, -.21), (.5, -.21), (-.5, .23), (.5, .23)], radius=.13), None


def angular_error(a, b):
    return abs((a - b + 180) % 360 - 180)


def bearing(v):
    return math.degrees(math.atan2(v[1], v[0])) % 360


def distribution(data):
    assert data and all(math.isfinite(x) for x in data)
    return dict(n=len(data), median=round(statistics.median(data), 3),
                p95=round(sorted(data)[math.ceil(.95 * len(data)) - 1], 3), maximum=round(max(data), 3))


def check_light(state, roll=0, pitch=0, count=6):
    passes = state["light"]
    assert len(passes) == count, (count, len(passes))
    first = passes[0]
    for key in ("lightDirection", "highlight", "ambientEdge", "light", "tilt"):
        assert all(item[key] == first[key] for item in passes), key
    x, y, softness = (float(s.removesuffix("px")) for s in state["shadow"].split()[:3])
    assert math.dist([x, y], [-14 * v for v in first["lightDirection"]]) < .001
    assert softness == 21 and state["shadow"].endswith("/ 1)")
    tilt = [math.sin(math.radians(value)) for value in (roll, pitch)]
    assert math.dist(first["tilt"], tilt) < 1e-5
    for item in passes:
        width, height = item["size"]
        k = min(1, min(width, height) / 152)
        for key, expected in (("bend", 7*k), ("fringe", 1.3*k), ("radius", min(48, width/2, height/2)),
                              ("shoulder", 34*k), ("falloff", 2.9)):
            assert abs(item[key][0] - expected) < .001, (key, item[key], expected)
    assert state["tint"] == "transparent" and state["backing"] == "0.44"
    assert state["recipe"] == RECIPE[:-2] + [roll, pitch]
    return first


class Server(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Trial:
    def __init__(self, browser, url, output, fallback=False):
        self.output = output
        self.errors, self.network = [], []
        p = self.page = browser.new_page(viewport=DESKTOP, device_scale_factor=1, reduced_motion="reduce")
        p.set_default_timeout(9000)
        p.add_init_script(PROBE)
        for event in ("pageerror", "websocket", "download", "requestfailed"):
            p.on(event, lambda _, key=event: self.errors.append(key))
        p.on("console", lambda m: self.errors.append(m.type) if m.type == "error" or "fixture." in m.text else None)
        p.on("request", lambda r: self.network.append((r.method, r.url)) if r.url.startswith("http") else None)
        p.goto(url + "?operator=1", wait_until="networkidle")
        self.ready("CSS fallback" if fallback else "WebGL 2")
        assert all(method == "GET" and path.startswith(url) for method, path in self.network)
        self.allowed = {("GET", url + path) for path in ("?operator=1", "index.html?reference=1")}
        self.allowed.update(("GET", url + f.relative_to(DIST).as_posix()) for f in (DIST / "assets").glob("*"))
        self.frames = {name: data for name, data, _ in corpus(*map(round, self.state()["size"]))}

    def ready(self, status=None):
        if status:
            self.page.wait_for_function("s=>document.querySelector('.km-status').textContent===s", arg=status)
        self.page.evaluate("()=>new Promise(f=>requestAnimationFrame(()=>requestAnimationFrame(()=>f(1))))")
        assert not self.errors, self.errors
        assert self.page.evaluate("document.documentElement.scrollWidth===innerWidth")

    def state(self):
        return self.page.evaluate(STATE)

    def click(self, name):
        self.page.get_by_role("button", name=name, exact=True).click()
        self.ready()

    def set(self, name, value):
        self.page.get_by_role("slider", name=name, exact=True).fill(str(value))
        self.ready()

    def load(self, data, jpeg=False):
        p = self.page
        before = p.evaluate("audit.reads")
        p.locator("input[type=file]").set_input_files({
            "name": "fixture.jpg" if jpeg else "fixture.png",
            "mimeType": "image/jpeg" if jpeg else "image/png",
            "buffer": self.frames[data] if isinstance(data, str) else data,
        })
        p.wait_for_function("n=>audit.reads>n", arg=before)
        self.ready()
        state = self.state()
        assert state["reads"] == before + 1, (before, state["reads"])
        return state

    def capture(self, name, stage=False):
        p = self.page
        p.mouse.move(1, 1)
        p.evaluate("document.activeElement.blur();scrollTo(0,0);document.querySelector('aside').scrollTop=0")
        self.ready()
        source = p.locator(".km-stage") if stage else p
        image = Image.open(io.BytesIO(source.screenshot())).convert("RGB")
        if self.output and name:
            image.save(self.output / (name + ".webp"), lossless=True)
        return image

    def close(self):
        p = self.page
        assert not self.errors and set(self.network) <= self.allowed, self.errors
        assert p.evaluate("!audit.writes && !localStorage.length && !sessionStorage.length")
        assert "fixture." not in p.content()
        print("Static local GETs", len(self.network), "extra requests and writes", 0)
        p.close()


    def calibration(self):
        results = {}
        for name, _, expected in corpus(*map(round, self.state()["size"])):
            state = self.load(name)
            lamp = check_light(state)
            measured = state["direction"]
            if expected is None:
                assert measured is None and state["cue"] == "Studio fallback", (name, state["cue"])
                assert state["confidence"] == 0
                assert angular_error(bearing(lamp["lightDirection"]), 292) < .001
                assert lamp["light"] == [76] and lamp["highlight"] == [1]*3
            else:
                assert measured is not None and angular_error(measured, expected) <= 15, (name, measured)
                assert angular_error(bearing(lamp["lightDirection"]), measured) < .001
            results[name] = summary(state)
            if expected is not None:
                results[name]["error"] = round(angular_error(measured, expected), 4)
            if name in ("gradient-left", "gradient-right", "white", "diffuse", "opposing", "competing"):
                self.capture(name)
        again = self.load("upper-left")
        assert summary(again) == {k: v for k, v in results["upper-left"].items() if k != "error"}
        print("Calibration", json.dumps(results))
        return results

    def comparisons(self):
        p = self.page
        p.get_by_label("Sample message").fill("How does the light change along the ridge?")
        self.click("Manual")
        manual = self.state()
        self.capture("manual")
        original = self.capture(None, True)
        a = check_light(manual)
        assert angular_error(bearing(a["lightDirection"]), 292) < .001 and a["light"] == [95]
        self.click("Wallpaper")
        environmental = self.state()
        self.capture("wallpaper")
        adaptive = self.capture(None, True)
        assert ImageChops.difference(original, adaptive).getbbox()
        assert manual["geometry"] == environmental["geometry"]
        self.click("Blended")
        for percent, expected in ((0, original), (100, adaptive)):
            self.set("Wallpaper blend", percent)
            assert not ImageChops.difference(expected, self.capture(None, True)).getbbox()
        self.set("Wallpaper blend", 50)
        mid = check_light(self.state())
        assert angular_error(bearing(mid["lightDirection"]), (292 + environmental["direction"]) / 2) < .001
        self.capture("blended")
        assert self.state()["reads"] == manual["reads"]
        assert self.state()["uploads"] == manual["uploads"]
        self.click("Wallpaper")
        self.set("Environmental color influence", 100)
        for name in ("warm", "cool"):
            state = self.load(name)
            full = check_light(state)
            r, _, b = full["highlight"]
            assert (r > b if name == "warm" else b > r)
            self.capture(name)
            color = self.capture(None, True)
            self.set("Environmental color influence", 0)
            clear = self.state()
            lamp = check_light(clear)
            assert lamp["highlight"] == [1, 1, 1]
            assert lamp["lightDirection"] == full["lightDirection"] and clear["shadow"] == state["shadow"]
            delta = ImageChops.difference(color, self.capture(None, True))
            assert delta.getbbox()
            for pane in p.locator("[data-glass=true]").all():
                (x, y, width, height) = pane.evaluate("""e=>{
                    const a=e.getBoundingClientRect(), s=e.closest('.km-stage').getBoundingClientRect();
                    return [a.x-s.x,a.y-s.y,a.width,a.height];
                }""")
                pad = height * .32
                core = tuple(round(v) for v in (x+pad, y+pad, x+width-pad, y+height-pad))
                assert not delta.crop(core).getbbox(), (name, core)
            self.set("Environmental color influence", 100)
        self.set("Roll", 22)
        self.set("Pitch", 26)
        tilted = self.state()
        lamp = check_light(tilted, 22, 26)
        radians = math.radians(tilted["direction"])
        assert angular_error(bearing(lamp["lightDirection"]), bearing([
            math.cos(radians)+lamp["tilt"][0], math.sin(radians)+lamp["tilt"][1]])) < .001
        assert tilted["geometry"] == state["geometry"] and tilted["reads"] == state["reads"]
        assert angular_error(bearing(lamp["lightDirection"]), tilted["direction"]) > 25
        self.capture("tilted")
        self.click("Level")
        self.click("Manual")
        assert check_light(self.state())["light"] == [95]
        self.click("Wallpaper")
        # The badge has its own white ink and dark plate, even at zero backing.
        samples = []
        for theme, backing in (("Light", 0), ("Dark", 100), ("Dark", 44)):
            self.click(theme)
            self.set("Readability backing", backing)
            badge = p.locator(".km-experiment [data-example=Codexify]")
            assert badge.evaluate("e=>getComputedStyle(e).color") == "rgb(255, 255, 255)"
            image = Image.open(io.BytesIO(badge.screenshot())).convert("RGB")
            dark = image.getpixel((9, image.height // 2))
            colors = image.getcolors(image.width * image.height)
            assert max(dark) < 30 and any(rgb == (255, 255, 255) for _, rgb in colors)
            samples.append(dark)
        assert len(set(samples)) == 1
        assert self.state()["geometry"] == state["geometry"]
        self.click("Load operator recipe")
        self.set("Environmental color influence", 35)
        print("Exact blend endpoints, neutral cores, tilt and badge", samples, bearing(lamp["lightDirection"]))

    def specimens(self):
        p = self.page
        baseline = self.state()
        first = check_light(baseline)

        def same_light(count):
            current = self.state()
            lamp = check_light(current, count=count)
            for key in ("lightDirection", "highlight", "ambientEdge", "light", "tilt"):
                assert lamp[key] == first[key]
            assert current["reads"] == baseline["reads"] and current["uploads"] == baseline["uploads"]

        for name, count in (("Chat composer", 1), ("Pill dock", 1), ("Icon button", 3),
                            ("Control pill", 2), ("Workspace", 6)):
            self.click(name)
            same_light(count)
        for category, count in (("Composer", 5), ("Dock", 5), ("Icons", 4), ("Pills", 4)):
            box = p.get_by_label(category + " glass")
            box.uncheck()
            self.ready()
            same_light(count)
            box.check()
            self.ready()
            same_light(6)
        badge = p.get_by_role("button", name="Codexify sample")
        badge.focus()
        p.keyboard.press("Space")
        assert badge.get_attribute("aria-pressed") == "true"
        assert badge.evaluate("e=>e.matches(':focus-visible') && !!e.querySelector('.km-badge')")
        p.keyboard.press("Space")
        assert badge.get_attribute("aria-pressed") == "false"
        assert self.state()["geometry"] == baseline["geometry"]
        print("PASS shared uniforms across five specimens and four independent switches, keyboard badge")

    def crops(self):
        p = self.page
        # Opposite ends of one panorama, with no light in the center crop.
        w, h = map(round, self.state()["size"])
        panorama = Image.new("RGB", (3*w, h))
        for i, name in ((0, "upper-left"), (2, "upper-right")):
            panorama.paste(Image.open(io.BytesIO(self.frames[name])), (i*w, 0))
        centered = self.load(png(panorama))
        assert centered["direction"] is None
        self.set("Horizontal position", 0)
        self.wait_read(centered)
        left = self.state()
        assert angular_error(left["direction"], 225) <= 15
        p.get_by_label("Horizontal position").evaluate("""e=>{
          const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
          for(let i=1;i<=100;i++){
            set.call(e,i);
            e.dispatchEvent(new Event("input",{bubbles:true}));
          }
        }""")
        self.wait_read(left)
        right = self.state()
        assert angular_error(right["direction"], 315) <= 15
        self.set("Vertical position", 100)
        p.wait_for_timeout(170)
        assert self.state()["reads"] == right["reads"]
        self.click("Contain")
        self.wait_read(right)
        low = self.state()
        self.set("Vertical position", 0)
        self.wait_read(low)
        high = self.state()
        # At one third scale these two sources occupy only about 2% of
        # the stage together. Neither should override the studio.
        assert all(s["cue"] == "Studio fallback" and s["confidence"] < 18 for s in (low, high))
        assert high["uploads"] == centered["uploads"]
        # A much broader central panel provides enough area to test the
        # bearing as the visible image moves from bottom to top.
        ImageDraw.Draw(panorama).rectangle((w, 0, 2*w, h), fill="white")
        uniform = self.load(png(panorama))
        self.click("Contain")
        self.wait_read(uniform)
        middle = self.state()
        self.set("Vertical position", 100)
        self.wait_read(middle)
        low = self.state()
        self.set("Vertical position", 0)
        self.wait_read(low)
        high = self.state()
        assert low["direction"] is not None and high["direction"] is not None
        assert 65 < low["direction"] < 115 and 245 < high["direction"] < 295
        assert high["uploads"] == uniform["uploads"]
        # An off-center, uniformly bright image in Contain must not use its
        # slate padding to manufacture evidence for a light source.
        bare = self.load(png(Image.new("RGB", (3*w, h), "white")))
        self.click("Contain")
        self.wait_read(bare)
        bar = self.state()
        self.set("Vertical position", 100)
        self.wait_read(bar)
        bottom = self.state()
        assert bottom["confidence"] == 0 and bottom["direction"] is None
        self.click("Cover")
        self.wait_read(bottom)
        assert self.state()["confidence"] == 0
        # Restoring a file also resets to centered Cover.
        cover = self.load(png(panorama))
        self.set("Horizontal position", 100)
        self.wait_read(cover)
        previous = self.state()
        self.click("Compare")
        self.wait_read(previous)
        compare = self.state()
        assert compare["size"][0] < previous["size"][0]
        def expected(state):
            width, height = state["size"]
            return bearing([width / 2 - (w/2 - .28*h)*height/h, -.28*height])
        assert angular_error(compare["direction"], expected(compare)) < 15, summary(compare)
        self.click("Lab")
        self.wait_read(compare)
        assert summary(self.state()) == summary(previous)
        before = self.state()
        p.set_viewport_size({"width": 390, "height": 844})
        self.wait_read(before)
        narrow = self.state()
        assert angular_error(narrow["direction"], expected(narrow)) < 15, summary(narrow)
        self.capture("narrow", True)
        p.set_viewport_size(DESKTOP)
        self.wait_read(narrow)
        assert summary(self.state()) == summary(previous)
        print("Pan, 100-event burst, unused axis, Contain, Compare and resize", [
            s["direction"] for s in (left, right, low, high, compare, narrow)])

    def wait_read(self, before):
        self.page.wait_for_function("n=>audit.reads>n", arg=before["reads"])
        self.page.wait_for_timeout(100)
        assert self.state()["reads"] == before["reads"] + 1

    def artwork(self, photos):
        p = self.page
        results = {}
        for name in ("Dusk", "Dawn", "Grid", "Interference"):
            before = self.state()
            self.click(name)
            self.wait_read(before)
            state = self.state()
            check_light(state)
            results[name] = summary(state)
            if name in ("Dusk", "Dawn"):
                self.capture(name.lower())
                if name == "Dusk":
                    self.click("Manual")
                    self.capture("dusk-manual")
                    self.click("Wallpaper")
        for name, digest in PHOTOS.items():
            data = (photos / name).read_bytes()
            assert hashlib.sha256(data).hexdigest() == digest, "Use only the documented CC BY fixture"
            state = self.load(data, jpeg=True)
            check_light(state)
            results[name] = summary(state)
            short = name.split(".")[0]
            self.capture(short)
            self.click("Manual")
            self.capture(short + "-manual")
            self.click("Wallpaper")
        assert p.evaluate("!audit.writes")
        print("Illustrations and photographs", json.dumps(results))
        return results


    def lifecycle(self):
        p = self.page
        self.click("Workspace")
        self.load("upper-left")
        self.capture("before-replacement")
        self.load("upper-right")
        self.capture("after-replacement")
        self.set("Environmental color influence", 0)
        initial = self.state()
        assert check_light(initial)["highlight"] == [1]*3
        p.locator("input[type=file]").set_input_files(
            dict(name="fixture.png", mimeType="image/png", buffer=b"invalid"))
        p.get_by_role("alert").wait_for()
        assert self.state() == initial
        # Pause one browser decode, let the next import win, then resolve it.
        p.evaluate("""() => {
          const original=HTMLImageElement.prototype.decode;
          HTMLImageElement.prototype.decode=function(){
            HTMLImageElement.prototype.decode=original;
            const done=original.call(this).catch(()=>{});
            return new Promise(resolve=>{window.releaseDecode=()=>done.then(resolve)});
          };
        }""")
        p.locator("input[type=file]").set_input_files(dict(
            name="fixture.png", mimeType="image/png", buffer=self.frames["warm"]))
        p.wait_for_function("()=>window.releaseDecode")
        winner = self.load("cool")
        p.evaluate("releaseDecode()")
        p.wait_for_timeout(125)
        assert self.state() == winner and winner["color"].startswith("#44")
        p.evaluate("audit.blocked=true")
        blocked = self.load("upper-left")
        p.wait_for_timeout(160)
        assert p.evaluate("audit.reads") == blocked["reads"]
        assert "Pixels unavailable" in p.locator(".km-environment").inner_text()
        assert angular_error(bearing(check_light(blocked)["lightDirection"]), 292) < .001
        p.evaluate("audit.blocked=false")
        restored = self.load("upper-right")
        assert summary(restored) == summary(initial)
        p.evaluate("""()=>{
          window.loss=document.querySelector('.km-optics').getContext('webgl2')
            .getExtension('WEBGL_lose_context');
          loss.loseContext();
        }""")
        self.ready("CSS fallback")
        p.evaluate("loss.restoreContext()")
        self.ready("WebGL 2")
        context = self.state()
        assert context["uploads"] == restored["uploads"] + 1 and context["reads"] == restored["reads"]
        assert context["light"] == restored["light"]
        cdp = p.context.new_cdp_session(p)
        cdp.send("Emulation.setEmulatedMedia", {"features": [
            {"name": "prefers-reduced-transparency", "value": "reduce"},
            {"name": "prefers-reduced-motion", "value": "reduce"}]})
        self.ready("Reduced transparency")
        assert p.locator("canvas").count() == 0 and p.locator("[data-solid=true]").count() == 6
        assert p.get_by_role("button", name="Wallpaper", exact=True).is_disabled()
        self.capture("reduced-transparency")
        cdp.send("Emulation.setEmulatedMedia", {"features": []})
        p.emulate_media(reduced_motion="reduce")
        self.ready("WebGL 2")
        assert self.state()["light"] == restored["light"]
        print("PASS obsolete decode, invalid image, blocked read, context recovery, Solid and restoration")

    def interrupt(self):
        p = self.page
        p.emulate_media(reduced_motion="no-preference")
        p.evaluate("audit.frames=[]")
        left = self.load("upper-left")
        # Replace a moving target, then change the motion preference live.
        p.wait_for_function("audit.frames.length >= 2")
        angle = path(p)[-1]
        assert angular_error(angle, left["direction"]) > 1
        winner = self.load("cool")
        p.emulate_media(reduced_motion="reduce")
        self.ready()
        end = self.state()
        assert angular_error(bearing(check_light(end)["lightDirection"]), winner["direction"]) < .001
        assert end["reads"] == left["reads"] + 1
        p.wait_for_timeout(350)
        assert self.state() == end
        print("PASS interrupted transition and live reduced motion", round(angle, 2), "to", summary(end))

    def performance(self):
        p = self.page
        # Repeat the approved inputs to measure replacement, not initial loading.
        for _ in range(4):
            self.load("upper-right")
        start = counters(p)
        samples = []
        for i in range(40):
            samples.append(self.load("upper-right" if i % 2 else "upper-left")["ms"])
        change = {k: v - start[k] for k, v in counters(p).items()}
        assert change["reads"] == change["uploads"] == change["created"] == change["revoked"] == 40
        assert change["textures"] == change["deleted"] == 40 and change["programs"] == change["freed"] == 0
        print("Replacement counters", change, "analysis ms", distribution(samples))

        self.load("wrap-start")
        p.evaluate("audit.frames=[]")
        self.load("wrap-end")
        p.wait_for_timeout(320)
        reduced_path = path(p)
        assert all(min(angular_error(angle, endpoint) for endpoint in (342, 18)) < 1 for angle in reduced_path)
        self.capture("reduced-motion")
        p.emulate_media(reduced_motion="no-preference")
        costs, spans, intervals, batches = [], [], [], []
        for i in range(10):
            p.evaluate("audit.frames=[];audit.timed=true")
            result = self.load("wrap-end" if i % 2 else "wrap-start")
            p.wait_for_timeout(355)
            angles = path(p)
            assert all(angular_error(angle, 0) < 20 for angle in angles)
            assert angular_error(angles[-1], result["direction"]) < .001
            assert any(angular_error(angle, 0) < 17 for angle in angles), angles
            signed = [(angle+180) % 360 - 180 for angle in angles]
            assert signed == sorted(signed, reverse=not i % 2), signed
            times = p.evaluate("audit.frames.map(f=>[f.time,f.cost])")
            assert all(cost is not None for _, cost in times)
            if i >= 2:
                # First pass uploads the new wallpaper under the old light.
                costs.extend(cost for _, cost in times[1:])
                spans.append(times[-1][0] - times[0][0])
                intervals.extend(b[0] - a[0] for a, b in zip(times[1:], times[2:]))
                batches.append(len(times) - 1)
        p.evaluate("audit.timed=false")
        self.ready()
        idle = counters(p)
        p.wait_for_timeout(5000)
        assert counters(p) == idle
        result = {"analysis_ms": distribution(samples), "change": change, "transition_ms": distribution(spans),
                  "six_draws_readback_ms": distribution(costs), "interval_ms": distribution(intervals),
                  "six_surface_frames": batches, "reduced_motion_angles": reduced_path, "idle_draws_5s": 0}
        print("Performance", json.dumps(result))
        return result

    def cleanup(self):
        p = self.page
        self.click("Remove wallpaper")
        self.ready()
        assert p.evaluate("audit.created===audit.revoked")
        self.click("Original")
        self.ready()
        final = counters(p)
        assert final["programs"] == final["freed"] and final["textures"] == final["deleted"], final
        print("Final resource counters", final)
        return final

    def fallback(self):
        p = self.page
        assert p.evaluate("!document.createElement('canvas').getContext('webgl2')")
        left = self.load("upper-left")
        right = self.load("upper-right")
        assert left["shadow"] != right["shadow"] and right["geometry"] == left["geometry"]
        assert right["draws"] == right["uploads"] == 0
        assert p.get_by_label("Environmental color influence").is_disabled()
        self.capture("css-fallback")
        self.click("Manual")
        assert p.get_by_label("Light angle", exact=True).is_enabled()
        self.click("Reset")
        assert p.evaluate("audit.created===audit.revoked")


def counters(page):
    return page.evaluate("""() => Object.fromEntries(['reads','uploads','draws','textures','deleted',
        'programs','freed','created','revoked'].map(k=>[k,audit[k]]))""")


def path(page):
    vectors = page.evaluate("""audit.frames.map(f=>{
      const v=f.passes[0].lightDirection;
      if(f.passes.length!==6||f.passes.some(p=>p.lightDirection!==v))throw Error('unshared light');
      return v;
    })""")
    return [bearing(v) for v in vectors]


def summary(state):
    return {key: round(state[key], 4) if isinstance(state[key], float) else state[key]
            for key in ("direction", "strength", "ambient", "color", "confidence", "cue")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Output directory outside this checkout")
    parser.add_argument("--photos", type=Path, help="Directory containing the two exact CC BY photos")
    options = parser.parse_args()
    photos = options.photos or Path(importlib.metadata.distribution("scikit-learn").locate_file("sklearn/datasets/images"))
    if options.capture:
        assert not options.capture.resolve().is_relative_to(Path.cwd().resolve())
        options.capture.mkdir(parents=True, exist_ok=True)
    assert (DIST / "index.html").is_file()
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Server, directory=str(DIST))) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
            run = Trial(browser, url, options.capture)
            backend = run.page.locator(".km-optics").evaluate("""c=>{
                const gl=c.getContext("webgl2"), ext=gl.getExtension("WEBGL_debug_renderer_info");
                return gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
            }""")
            report = dict(browser=browser.version, gpu=backend, os=platform.platform(), viewport=DESKTOP, dpr=1)
            print(report)
            report["calibration"] = run.calibration()
            run.comparisons()
            run.specimens()
            run.crops()
            report["artwork"] = run.artwork(photos)
            run.lifecycle()
            run.interrupt()
            report["timing"] = run.performance()
            report["final"] = run.cleanup()
            run.close()
            browser.close()
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
            run = Trial(browser, url, options.capture, fallback=True)
            run.fallback()
            run.close()
            browser.close()
        server.shutdown()
    if options.capture:
        (options.capture / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print("PASS environmental illumination and separate WebGL-disabled fallback")


if __name__ == "__main__":
    main()
