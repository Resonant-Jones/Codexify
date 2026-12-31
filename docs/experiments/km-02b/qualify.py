"""KM-02B Cloud browser checks. Build the isolated lab first.

Run from the repository root with Python, Playwright, Pillow and Chromium.
--capture regenerates only KM-02B's synthetic evidence. No operator file is read.
"""
import argparse
import base64
import importlib.util
import math
import platform
import shutil
import statistics
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent
# Reuse the frozen decoder fixtures, request monitor and composer assertions
# without writing regenerated screenshots or bytecode to the KM-02A directory.
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("km02a", HERE.parent / "km-02/qualify.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
DESKTOP, NARROW = old.DESKTOP, old.NARROW
KINDS = {"Chat composer": 1, "Pill dock": 1, "Icon button": 3, "Control pill": 2, "Workspace": 6}
STATES = ("Resting", "Hover", "Pressed", "Selected", "Keyboard focus", "Disabled")
MASKS = {"Composer": 1, "Dock": 1, "Icons": 2, "Pills": 2}

# Read the active viewports before the default drawing buffer is discarded.
# No shader, context options or uniforms are replaced. Timing uses a fresh page.
PROBE = """()=>{
  const proto=WebGL2RenderingContext.prototype;
  const draw=proto.drawArrays, clear=proto.clear;
  window.passes=[];
  proto.clear=function(...args){
    passes.length=0;
    return clear.apply(this,args);
  };
  proto.drawArrays=function(...args){
    const result=draw.apply(this,args), prog=this.getParameter(this.CURRENT_PROGRAM);
    const u=name=>this.getUniform(prog,this.getUniformLocation(prog,name));
    const [l,b,w,h]=this.getParameter(this.VIEWPORT);
    const [width,height]=u('size'), pixels=[];
    const dx=Math.max(1,Math.floor(w*6/152)), dy=Math.max(1,Math.floor(h*6/152));
    const inset=Math.max(1,Math.min(dx,dy));
    for(const [x,y] of [[inset,h>>1],[w-1-inset,h>>1],[w>>1,inset],[w>>1,h-1-inset],
                         [w>>1,h>>1],[0,0]]){
      const bytes=new Uint8Array(4);
      this.readPixels(l+x,b+h-1-y,1,1,this.RGBA,this.UNSIGNED_BYTE,bytes);
      pixels.push([(x+.5)*width/w,(y+.5)*height/h,...bytes]);
    }
    passes.push({w:width,h:height,viewport:[l,b,w,h],px:pixels,
      radius:u('radius'),bend:u('bend'),fringe:u('fringe'),shoulder:u('shoulder'),
      light:Array.from(u('lightDirection')),tilt:Array.from(u('tilt'))});
    return result;
  };
}"""

BOXES = """()=>{
  const stage=document.querySelector('.km-experiment'), s=stage.getBoundingClientRect();
  const rect=e=>{const r=e.getBoundingClientRect();return [r.x-s.x,r.y-s.y,r.width,r.height]};
  const list=[...stage.querySelectorAll('[data-glass=true]')];
  return {size:[s.width,s.height],canvas:rect(stage.querySelector('canvas')),
    panes:list.map(e=>[e.dataset.surface,...rect(e)]),passes};
}"""
GEOMETRY = """()=> {
  const stage=document.querySelector('.km-experiment'), s=stage.getBoundingClientRect();
  return [...stage.querySelectorAll('button,textarea,[data-surface]')].map(e=>{
    const r=e.getBoundingClientRect();
    // Hidden narrow dock tabs have no scene-relative origin.
    return [r.width ? r.x-s.x : 0, r.height ? r.y-s.y : 0, r.width,r.height,getComputedStyle(e).font];
  });
}"""


class Workshop(old.Run):
    def __init__(self, browser, url, capture, fallback=False):
        super().__init__(browser, url, False, fallback)
        self.save = capture
        self.colors = self.max_error = self.originals = self.centers = 0
        if not fallback:
            self.page.evaluate(PROBE)

    def capture_view(self, name, stage=False):
        if not self.save:
            return
        p = self.page
        p.mouse.move(1, 1)
        p.evaluate("document.activeElement.blur();scrollTo(0,0)")
        self.ready()
        opts = dict(type="jpeg", quality=94, path=HERE / "captures" / (name + ".jpg"))
        if name == "icon":
            b = p.locator(".km-gallery").bounding_box()
            p.screenshot(clip=dict(x=b["x"]-56, y=b["y"]-56, width=b["width"]+112,
                                  height=b["height"]+112), scale="device", **opts)
        elif stage:
            p.locator(".km-stage").screenshot(scale="device", **opts)
        else:
            p.screenshot(full_page=True, scale="css", **opts)

    def state(self, name):
        self.page.get_by_label("Interaction state").select_option(name)

    def slider(self, name, value):
        self.page.get_by_role("slider", name=name, exact=True).fill(str(value))

    def wait_original(self, count):
        self.page.wait_for_function("""n=>{
          const a=document.querySelector('iframe')?.contentDocument?.querySelectorAll('canvas');
          return a?.length===n && Array.from(a).every(c=>c.samples);
        }""", arg=count)

    def inspect(self, count, shoulder, radius, tilt=(0, 0), angle=310):
        data = self.page.evaluate(BOXES)
        assert len(data["panes"]) == len(data["passes"]) == count, data["panes"]
        tx, ty = [math.sin(math.radians(v)) for v in tilt]
        lx = math.cos(math.radians(angle)) + tx
        ly = math.sin(math.radians(angle)) + ty
        length = math.hypot(lx, ly)
        cx, cy, _, _ = data["canvas"]
        for (kind, x, y, w, h), draw in zip(data["panes"], data["passes"]):
            assert abs(draw["w"]-w) < .001 and abs(draw["h"]-h) < .001
            assert abs(draw["shoulder"]-shoulder*h/152) < .001 and 0 < draw["shoulder"] < h/2
            assert draw["radius"] == (h/2 if kind == "icon" else min(radius, h/2))
            assert math.dist(draw["light"], [lx/length, ly/length]) < .0001
            assert math.dist(draw["tilt"], [tx, ty]) < .0001
            vx, vy, vw, vh = draw["viewport"]
            assert abs(vx-(x-cx)*self.dpr) <= 1
            assert abs(vy+vh-(data["canvas"][3]-y+cy)*self.dpr) <= 1
            assert abs(vw-w*self.dpr) <= 1 and abs(vh-h*self.dpr) <= 1
            assert draw["px"][4][2:] == [0]*4, ("center", kind, draw)
            assert draw["px"][5][2:] == [0]*4, ("outside", kind, draw)
            self.centers += 1
        return data

    def matrix_b(self):
        p = self.page
        self.click("Reset")
        self.upload("landscape", method="keyboard")
        uploads = p.evaluate("audit.uploads")
        runs = 0
        for scene in ("Dusk", "Dawn", "Grid", "Interference", "Custom"):
            self.click(scene)
            self.ready("WebGL 2")
            uploads += 1
            for size in (DESKTOP, NARROW):
                self.size(size)
                for name, count in KINDS.items():
                    self.click(name)
                    self.ready("WebGL 2")
                    for polarity in ("Light", "Dark"):
                        self.click(polarity)
                        geometry = p.evaluate(GEOMETRY)
                        for shoulder, radius, roll in ((8, 12, -30), (64, 48, 30)):
                            for axis, v in (("Shoulder", shoulder), ("Radius", radius),
                                            ("Roll", roll), ("Pitch", -roll)):
                                self.slider(axis, v)
                            data = self.inspect(count, shoulder, radius, (roll, -roll))
                            after = p.evaluate(GEOMETRY)
                            assert geometry == after, (scene, size, name, polarity, shoulder,
                                [(a, b) for a, b in zip(geometry, after) if a != b][:2])
                            for draw in data["passes"]:
                                assert abs(draw["bend"] - 14*draw["h"]/152) < .001
                                assert abs(draw["fringe"] - .8*draw["h"]/152) < .001
                            runs += 1
            assert p.evaluate("audit.uploads") == uploads
            print("PASS", scene, "cumulative cases", runs, "clear centers and corners", self.centers)
        assert runs == 200 and self.centers == 520
        self.size(DESKTOP)
        self.click("Reset")
        self.ready("WebGL 2")

    def alignment(self):
        """Check the displaced sample at each straight edge against an independent ramp."""
        p = self.page
        self.click("Workspace", "Content")
        self.preset("Bend only")
        for shape in ("landscape", "portrait", "square"):
            self.upload(shape, ramp=True)
            iw, ih, _ = old.SHAPES[shape]
            for view in ("Lab", "Compare"):
                self.click(view)
                for size in (DESKTOP, NARROW):
                    self.size(size)
                    for mode, x, y in (("Cover", 0, 100), ("Cover", 100, 0),
                                       ("Contain", 0, 100), ("Contain", 100, 0)):
                        self.fit(mode, x, y)
                        data = self.inspect(6, 38, 24)
                        w, h = data["size"]
                        ratio = (max if mode == "Cover" else min)(w/iw, h/ih)
                        sw, sh = iw*ratio, ih*ratio
                        dx, dy = (w-sw)*x/100, (h-sh)*y/100

                        def compare(px, py, actual, ref=None):
                            inside = dx <= px < dx+sw and dy <= py < dy+sh
                            rgb = (15+230*(px-dx)/sw, 15+230*(py-dy)/sh, 176)
                            if not ref:
                                expected = list(rgb if inside else old.SLATE) + [255]
                                self.colors += 1
                            else:
                                # Production adds a .06 bevel. Dock uses the edge-only
                                # shader, composer premultiplies by .83 inside the pane.
                                alpha = 0 if ref == "dock" or not inside else .83
                                factor = 1 if ref == "dock" else alpha
                                expected = [(v+255*.06)*factor for v in (rgb if inside else [0]*3)]
                                expected.append(alpha*255)
                                self.originals += 1
                            error = max(abs(a-round(b)) for a, b in zip(actual, expected))
                            self.max_error = max(self.max_error, error)
                            assert error <= 6, (shape, size, mode, ref, px, py, actual, expected)

                        for (_, left, top, width, height), draw in zip(data["panes"], data["passes"]):
                            for (px, py, *rgba), (nx, ny) in zip(draw["px"], [(-1, 0), (1, 0), (0, -1), (0, 1)]):
                                k = height/152
                                depth = min(px, width-px, py, height-py)
                                t = min(1, depth/(38*k))
                                move = 18*k*(1-t*t*(3-2*t))**1.8
                                compare(left+px+nx*move, top+py+ny*move, rgba)

                        if view == "Compare":
                            self.wait_original(2)
                            reference = p.frames[1].evaluate("""()=>[...document.querySelectorAll('canvas')].map(c=>{
                              const r=c.getBoundingClientRect();
                              return [c.closest('.km-dock')?'dock':'composer',
                                      r.left,innerHeight-r.bottom,r.width,r.height,c.samples];
                            })""")
                            for kind, left, top, width, height, samples in reference:
                                _, bx, by, bw, bh = next(b for b in data["panes"] if b[0] == kind)
                                # The production composer uses a 1 CSS px inset border.
                                assert abs(left+width/2-bx-bw/2) < 1 and abs(top+height/2-by-bh/2) < 1
                                for px, py, *rgba in samples:
                                    compare(left+px, top+py, rgba, kind)
            print("PASS", shape, "cumulative Lab", self.colors, "reference", self.originals, "peak", self.max_error)
        assert self.colors == 1152 and self.originals == 240
        self.size(DESKTOP)
        self.click("Reset")
        self.ready("WebGL 2")

    def interactions_b(self):
        p = self.page
        self.click("Workspace")
        self.upload("portrait", method="drop")
        self.fit("Contain", 70, 50)
        p.get_by_label("Sample message").fill("Keep this draft")
        start = p.evaluate("audit.uploads")
        self.ready("WebGL 2")
        assert p.evaluate("audit.textures-audit.deleted===1 && audit.urls.length===1")
        before = p.evaluate(GEOMETRY)
        for mode, bend, fringe in (("Bend only", 18, 0), ("Dispersion only", 0, 4), ("Flat control", 0, 0)):
            self.preset(mode)
            for draw in self.inspect(6, 38, 24)["passes"]:
                assert abs(draw["bend"]-bend*draw["h"]/152) < .001
                assert abs(draw["fringe"]-fringe*draw["h"]/152) < .001
        self.preset("Balanced")
        self.slider("Smoke", 70)
        self.slider("Elevation", 20)
        self.slider("Shadow", 56)
        self.slider("Softness", 15)
        effects = p.locator('[data-glass=true]').evaluate_all("""els=>els.map(e=>{
            const s=getComputedStyle(e);return [s.boxShadow,s.getPropertyValue('--density')];
        })""")
        assert len(effects) == 6 and all(v == effects[0] for v in effects)
        assert "15px" in effects[0][0] and effects[0][1] == "0.7"
        for category, count in MASKS.items():
            p.get_by_label(category+" glass").uncheck()
            self.inspect(6-count, 38, 24)
            assert p.locator('[data-solid=true]').count() == count
            assert p.evaluate(GEOMETRY) == before
            p.get_by_label(category+" glass").check()
        for category in MASKS:
            p.get_by_label(category+" glass").uncheck()
        assert not p.evaluate("passes.length") and p.locator('[data-solid=true]').count() == 6
        for category in MASKS:
            p.get_by_label(category+" glass").check()
        assert p.get_by_label("Sample message").input_value() == "Keep this draft"
        for sample in ("Guardian sample", "Add sample", "Focus sample"):
            button = p.get_by_role("button", name=sample, exact=True)
            p.mouse.move(0, 0)
            cue = "e=>getComputedStyle(e,'::after').boxShadow"
            rest = button.evaluate(cue)
            button.hover()
            hover = button.evaluate(cue)
            p.mouse.down()
            down = button.evaluate(cue)
            assert p.evaluate(GEOMETRY) == before
            p.mouse.up()
            assert len({rest, hover, down}) == 3
            assert button.get_attribute("aria-pressed") == "true" and button.locator(".km-badge").is_visible()
            button.press("Space")
            assert button.get_attribute("aria-pressed") == "false"
            assert button.evaluate("e=>e.matches(':focus-visible') && getComputedStyle(e).outlineStyle!='none'")
        for state in STATES:
            self.state(state)
            assert p.evaluate(GEOMETRY) == before
            sample = p.get_by_role("button", name="Guardian sample", exact=True)
            assert sample.get_attribute("data-state") == state
            assert sample.is_disabled() == (state == "Disabled")
        self.state("Live")
        self.click("Compare")
        self.wait_original(2)
        assert p.evaluate("audit.uploads") == start
        self.ready("WebGL 2")
        for i in range(6):
            self.upload(list(old.SHAPES)[i % 3])
            self.wait_original(2)
            assert p.evaluate("audit.textures-audit.deleted===1 && audit.urls.length===2")
            assert p.frames[1].evaluate("audit.textures-audit.deleted===2")
            assert p.evaluate("audit.uploads") == start+i+1
        print("PASS masks, controls, states, six replacements, one Lab texture, two reference textures")
        self.click("Lab")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===1")
        idle = p.evaluate("audit.draws")
        p.wait_for_timeout(600)
        assert p.evaluate("audit.draws") == idle
        p.evaluate("""()=>{
          window.loss=document.querySelector('.km-optics').getContext('webgl2').getExtension('WEBGL_lose_context');
          loss.loseContext();
        }""")
        self.ready("CSS fallback")
        self.upload("landscape")
        p.get_by_label("Icons glass").uncheck()
        p.evaluate("loss.restoreContext()")
        self.ready("WebGL 2")
        self.inspect(4, 38, 24)
        p.get_by_label("Icons glass").check()
        self.inspect(6, 38, 24)
        self.click("Remove wallpaper")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===0 && audit.textures-audit.deleted===1")
        self.upload("portrait")
        self.click("Reset")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===0 && audit.created===audit.revoked")
        print("PASS 600 ms idle, loss, replacement, restore, removal and reset")

    def views(self):
        p = self.page
        self.click("Workspace")
        self.upload("portrait")
        self.size((960, 745))
        # At this size the Lab and stacked Compare panes have identical
        # dimensions. Relying on a resize to update offsets used to miss it.
        initial = self.inspect(6, 38, 24)
        for view in ("Compare", "Lab"):
            self.click(view)
            self.ready("WebGL 2", reference=view == "Compare")
            data = self.inspect(6, 38, 24)
            assert initial["panes"] == data["panes"] and initial["canvas"] == data["canvas"]
        self.click("Original")
        for name, layers in zip(KINDS, [1, 1, 0, 0, 2]):
            self.click(name)
            self.ready("Original layer")
            assert p.locator(".km-optics").count() == 0
            assert p.get_by_label("Material preset").is_disabled()
            assert p.get_by_label("Horizontal position").is_enabled()
            if layers:
                self.wait_original(layers)
            else:
                assert p.locator("iframe").count() == 0
            if name != "Chat composer":
                assert p.get_by_text("Representative fixture", exact=True).is_visible()
        self.click("Reset")
        self.size(DESKTOP)
        self.ready("WebGL 2")
        print("PASS same-size view changes and all five Original references")

    def keyboard_b(self):
        p = self.page
        self.upload("portrait", method="drop")
        self.click("Workspace")
        targets = p.locator("button:enabled:visible, textarea:enabled:visible, select:enabled:visible, input:enabled:visible")
        visible = """e=>{
          const b=e.getBoundingClientRect();
          return e.matches(':focus-visible') && e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));
        }"""
        for size in (DESKTOP, NARROW, (320, 680), (960, 660)):
            self.size(size)
            for view in ("Lab", "Compare"):
                self.click(view)
                self.ready("WebGL 2", reference=view == "Compare")
                count = targets.count()
                assert count > 45
                for reverse in (False, True):
                    p.evaluate("scrollTo(0,0)")
                    order = list(range(count))
                    if reverse:
                        order.reverse()
                    targets.nth(order[0]).focus()
                    for index in order[1:]:
                        p.keyboard.press("Shift+Tab" if reverse else "Tab")
                        current = targets.nth(index)
                        assert current.evaluate(visible), (size, view, index, reverse,
                            current.evaluate("e=>[e.ariaLabel,e.className,e.textContent,e.getBoundingClientRect().top]"))
                print("PASS keyboard", size, view, count)
        self.click("Reset")
        self.size(DESKTOP)

    def gallery(self):
        p = self.page
        self.click("Reset")
        self.size((1440, 920))
        self.click("Dusk")
        self.ready("WebGL 2")
        self.capture_view("composer")
        self.click("Pill dock", "Dawn", "Light")
        self.preset("Tilt study")
        self.click("Guardian sample")
        self.capture_view("dock")
        self.click("Icon button", "Interference", "Dark")
        self.preset("Prismatic")
        self.state("All states")
        self.capture_view("icon", stage=True)
        self.click("Control pill", "Grid")
        self.preset("Balanced")
        self.state("Live")
        self.click("Focus sample")
        self.capture_view("pill")
        self.click("Dawn")
        self.state("All states")
        self.capture_view("states", stage=True)
        self.click("Reset", "Workspace")
        self.upload("landscape")
        self.fit("Cover", 66, 50)
        self.preset("Tilt study")
        self.click("Guardian sample", "Library control")
        p.get_by_label("Sample message").fill("Where does the last light reach the ridge?")
        self.capture_view("workspace")
        self.click("Compare")
        self.wait_original(2)
        self.capture_view("compare")
        self.click("Lab")
        self.fit("Contain", 25, 50)
        for name in ("Dock", "Pills"):
            p.get_by_label(name+" glass").uncheck()
        self.inspect(3, 38, 24, (24, 16), 270)
        self.capture_view("selective")
        for name in ("Dock", "Pills"):
            p.get_by_label(name+" glass").check()
        self.size(NARROW)
        self.upload("portrait")
        self.fit("Cover", 50, 30)
        self.capture_view("narrow")
        self.size(DESKTOP)
        self.click("Compare")
        self.wait_original(2)
        client = p.context.new_cdp_session(p)
        client.send("Emulation.setEmulatedMedia", {"features": [
            {"name": "prefers-reduced-transparency", "value": "reduce"},
            {"name": "prefers-reduced-motion", "value": "reduce"}]})
        self.ready("Reduced transparency")
        p.frame_locator("iframe").locator('.km-pane[data-solid="true"]').wait_for()
        assert all(frame.locator("canvas").count() == 0 for frame in p.frames)
        assert p.locator("[data-surface][data-solid=true]").count() == 12
        assert p.evaluate("audit.urls.length===1 && audit.textures===audit.deleted")
        assert p.get_by_label("Rendering").is_disabled()
        assert p.evaluate("document.getAnimations().length===0")
        self.capture_view("reduced")
        client.send("Emulation.setEmulatedMedia", {"features": []})
        self.ready("WebGL 2")
        self.wait_original(2)
        self.inspect(6, 38, 24, (24, 16), 270)
        self.click("Reset")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===0")
        print("PASS individual specimens, comparison, reduced transparency and live restoration")

    def fallback_b(self):
        p = self.page
        self.click("Workspace")
        self.upload("landscape", method="drop")
        self.fit("Cover", 60, 20)
        self.click("Guardian sample")
        self.ready("CSS fallback")
        assert p.get_by_label("Bend", exact=True).is_disabled()
        assert p.get_by_label("Smoke", exact=True).is_enabled()
        assert p.locator('[data-glass=true]').count() == 6
        self.capture_view("fallback")
        p.get_by_label("Icons glass").uncheck()
        self.click("Compare")
        p.frame_locator("iframe").locator(".km-dock").wait_for()
        self.size(NARROW)
        self.fit("Contain", 0, 100)
        assert p.locator('[data-glass=true]').count() == 4
        p.get_by_label("Rendering").select_option("No WebGL")
        self.ready()
        assert all(frame.locator("canvas").count() == 0 for frame in p.frames)
        assert all(frame.evaluate("audit.draws===0") for frame in p.frames)
        self.click("Reset")
        self.ready("CSS fallback")
        assert p.evaluate("audit.urls.length===0")
        print("PASS disabled WebGL and explicit fallback")

# No diagnostic readback hooks on this page. Count calls, then synchronize
# once per update with a single pixel from the default WebGL drawing buffer.
COUNT = """()=>{
  const gl=WebGL2RenderingContext.prototype;
  window.count={createTexture:0,deleteTexture:0,texImage2D:0,drawArrays:0};
  for(const name of Object.keys(count)){
    const original=gl[name];
    gl[name]=function(...args){count[name]++;return original.apply(this,args)};
  }
}"""
BENCH = """async()=>{
  const c=document.querySelector('.km-optics'),gl=c.getContext('webgl2');
  const ext=gl.getExtension('WEBGL_debug_renderer_info');
  const device=gl.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:gl.RENDERER);
  const slider=document.querySelector('input[aria-label="Bend"]');
  const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
  const pixel=new Uint8Array(4), rows=[];
  for(let i=0;i<46;i++){
    await new Promise(r=>requestAnimationFrame(r));
    const calls=count.drawArrays, uploads=count.texImage2D, start=performance.now();
    set.call(slider,i%2?'11':'19');
    slider.dispatchEvent(new Event('input',{bubbles:true}));
    await Promise.resolve();
    const submitted=performance.now();
    gl.readPixels(c.width>>1,15,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
    const done=performance.now();
    if(i>=6) rows.push([submitted-start,done-start,count.drawArrays-calls,count.texImage2D-uploads]);
  }
  return {rows,device,width:c.width,height:c.height,live:count.createTexture-count.deleteTexture,
          uploads:count.texImage2D,canvases:document.querySelectorAll('canvas').length};
}"""


def measure(browser, url, capture):
    p = browser.new_page(device_scale_factor=2, reduced_motion="reduce")
    p.add_init_script("(" + COUNT + ")()")
    requests = []
    p.on("request", lambda r: requests.append((r.method, r.url)) if r.url.startswith("http") else None)
    p.goto(url, wait_until="networkidle")
    p.wait_for_function("document.querySelector('[role=status]').textContent==='WebGL 2'")
    payload = p.evaluate(old.GENERATE, [*old.SHAPES["landscape"], False])
    p.locator("input[type=file]").set_input_files(dict(
        name="synthetic.jpg", mimeType="image/jpeg", buffer=base64.b64decode(payload)))
    p.get_by_role("button", name="Custom", exact=True).wait_for()
    rows = []
    for size in (DESKTOP, NARROW):
        p.set_viewport_size(dict(zip(("width", "height"), size)))
        for mode in ("Chat composer", "Workspace"):
            p.get_by_role("button", name=mode, exact=True).click()
            p.get_by_label("Material preset").select_option("Tilt study")
            p.evaluate("scrollTo(0,0)")
            data = p.evaluate(BENCH)
            assert data["live"] == data["canvases"] == 1
            assert data["uploads"] == 2  # Initial Dusk, then imported landscape.
            assert all(draws == KINDS[mode] and uploads == 0 for _, _, draws, uploads in data["rows"])
            times = []
            for i in (0, 1):
                sample = sorted(v[i] for v in data["rows"])
                times += [statistics.median(sample), sample[math.ceil(.95*len(sample))-1]]
            row = (f"| {size[0]} × {size[1]} | {mode} | {data['width']} × {data['height']} "
                   f"| {KINDS[mode]} | " + " | ".join(f"{v:.2f}" for v in times) + " |")
            print(row)
            rows.append(row)
    assert all(m == "GET" and u.startswith(url) for m, u in requests)
    p.close()
    if capture:
        (HERE / "measurements.md").write_text(f"""# Rendering cost in Cloud

Chromium {browser.version} reported {data['device']}. This is a software-rendered
browser trial. Hardware GPU performance is unmeasured.

| CSS viewport | Specimen | Drawing buffer | Draws per change | Submit median | Submit p95 | Sync median | Sync p95 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
""" + "\n".join(rows) + """

All timings are in milliseconds. On the isolated build, each row used a
1440 × 720 synthetic JPEG at centered Cover, Tilt study, Dark, Lab mode
and device scale factor 2. There were six warmups and 40 timed Bend changes
per row, alternating 19 and 11 CSS px once per browser animation frame.
The p95 uses the nearest rank.

**Submit** includes the input event, React update and WebGL command submission.
**Sync** measures the same interval through a synchronous one-pixel readback
from the composer region. This deliberately includes readback overhead.
Neither measure is frame rate, presentation latency or GPU-only time.

The timing page counted draw, upload and texture lifetime calls without
the alignment probes. Both specimens shared the same single experimental
canvas, WebGL 2 context and one live texture. The only texture uploads were
initial Dusk and the imported JPEG. No timed change re-uploaded a texture.
Compare mode's separate production references are outside these timings.
""", encoding="utf-8")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    if args.capture:
        (HERE / "captures").mkdir(exist_ok=True)
    assert (old.DIST / "index.html").is_file()
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(old.Server, directory=str(old.DIST))) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        with sync_playwright() as pw:
            for fallback in (False, True):
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True,
                                             args=["--disable-webgl"] if fallback else [])
                print(platform.platform(), "Chromium", browser.version, "fallback" if fallback else "WebGL 2")
                run = Workshop(browser, url, args.capture, fallback)
                if fallback:
                    run.fallback_b()
                else:
                    run.matrix_b()
                    run.alignment()
                    run.interactions_b()
                    run.views()
                    run.keyboard_b()
                    run.gallery()
                run.check_privacy()
                if not fallback:
                    measure(browser, url, args.capture)
                    # Reuse KM-02A's import, recovery and numerical checks verbatim.
                    base = old.Run(browser, url, False)
                    base.interactions()
                    base.matrix()
                    base.variants()
                    base.check_privacy()
                browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
