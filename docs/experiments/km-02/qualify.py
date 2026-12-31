"""KM-02A browser checks. Run from the root after building the isolated entry.

Requires Playwright for Python, Pillow and Chromium. All input fixtures are
created in memory. --capture writes only the eight named synthetic screenshots.
"""
import argparse
import base64
import io
import math
import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright


DIST = Path("frontend/src/dev/kinetic-materials/dist").resolve()
CAPTURES = Path(__file__).parent / "captures"
SHAPES = {
    "landscape": (1440, 720, "image/jpeg"),
    "portrait": (720, 1200, "image/png"),
    "square": (960, 960, "image/webp"),
}
DESKTOP, NARROW = (1366, 768), (390, 844)
SLATE = [21, 32, 50]

# The diagnostic raster encodes the source coordinate in red and green.
# The screenshot series uses a second, asymmetric scene with the same sizes.
GENERATE = """([w,h,type,ramp])=>{
  const c=document.createElement('canvas'), g=c.getContext('2d');
  c.width=w; c.height=h;
  if(ramp){
    const a=g.createImageData(w,h);
    for(let y=0;y<h;y++) for(let x=0;x<w;x++){
      const j=(y*w+x)*4;
      a.data[j]=15+230*(x+.5)/w;
      a.data[j+1]=15+230*(y+.5)/h;
      a.data[j+2]=176; a.data[j+3]=255;
    }
    g.putImageData(a,0,0);
  } else {
    const paint=g.createLinearGradient(0,0,w*.2,h*.8);
    paint.addColorStop(0,'#051947');paint.addColorStop(.42,'#7766bd');
    paint.addColorStop(.81,'#f79489');paint.addColorStop(1,'#ffe0a3');
    g.fillStyle=paint;g.fillRect(0,0,w,h);
    for(let i=1;i<110;i++){
      g.fillStyle='#fff7ce';g.fillRect((i*307)%w,(i*i*11)%(.44*h),2,2);
    }
    const radius=Math.min(w,h)*.205;
    g.fillStyle='#ffefb6';
    g.beginPath();g.arc(.70*w,.36*h,radius,0,Math.PI*2);g.fill();
    g.strokeStyle='#fff8d365';g.lineWidth=1.5;
    for(const k of [1.13,1.19,1.85]){
      g.beginPath();g.arc(.70*w,.36*h,radius*k,0,Math.PI*2);g.stroke();
    }
    for(const [k,color] of ['#ca6177','#82447a','#423376','#292962','#14214a','#081b36'].entries()){
      const y=h*(.51+k*.081);
      g.beginPath();g.moveTo(0,h);
      for(let x=0;x<=w;x++){
        const t=x/w*6;
        g.lineTo(x,y+h*(.078*Math.sin(t+k*.85)+.04*Math.cos(t*2.37-k)+.018*Math.sin(t*4+k)));
      }
      g.lineTo(w,h);g.closePath();g.fillStyle=color;g.fill();
      g.strokeStyle='#ffb9a38c';g.lineWidth=2;g.stroke();
    }
    g.strokeStyle='#c3f7ff99';g.lineWidth=2;
    g.beginPath(); g.moveTo(w*.14,0);g.lineTo(w*.14,h);
    g.moveTo(0,h*.72);g.lineTo(w,h*.72);g.stroke();
    g.fillStyle='#e2f7ff';g.font='bold 20px monospace';
    g.fillText('N  01',w*.14+10,h*.72-10);
  }
  const data=c.toDataURL(type, .97);
  if(!data.startsWith('data:'+type+';')) throw Error('Missing browser encoder');
  return data.split(',')[1];
}"""

# Read in the draw call while the default framebuffer is still defined.
# Do not request a different WebGL configuration or patch shader source.
MONITOR = """()=>{
  const m=window.audit={urls:[],created:0,revoked:0,textures:0,deleted:0,
    uploads:0,draws:0,writes:0,beacons:0};
  const watch=(obj,name,fn)=>{
    const real=obj[name];
    obj[name]=function(...args){
      const value=real.apply(this,args);
      fn(this,value,...args);
      return value;
    }
  };
  watch(URL,'createObjectURL',(_,url)=>{m.urls.push(url);m.created++});
  watch(URL,'revokeObjectURL',(_,v,url)=>{m.urls=m.urls.filter(u=>u!==url);m.revoked++});
  // Count writes in the same-origin reference even after its frame is closed.
  const shared=window.top===window ? m : window.top.audit;
  watch(Storage.prototype,'setItem',()=>shared.writes++);
  watch(IDBFactory.prototype,'open',()=>shared.writes++);
  watch(Navigator.prototype,'sendBeacon',()=>shared.beacons++);
  const gl=WebGL2RenderingContext.prototype;
  watch(gl,'createTexture',()=>m.textures++);
  watch(gl,'deleteTexture',()=>m.deleted++);
  watch(gl,'texImage2D',()=>m.uploads++);
  watch(gl,'drawArrays',ctx=>{
    m.draws++;
    const c=ctx.canvas, w=c.width, h=c.height, box=c.getBoundingClientRect();
    const x=Math.round(w*6/box.width), y=Math.round(h*6/box.height);
    c.samples=[[x,h>>1],[w-1-x,h>>1],[w>>1,y],[w>>1,h-1-y],[w>>1,h>>1]].map(([a,b])=>{
      const bytes=new Uint8Array(4);
      ctx.readPixels(a,h-1-b,1,1,ctx.RGBA,ctx.UNSIGNED_BYTE,bytes);
      return [(a+.5)*box.width/w,(b+.5)*box.height/h,...bytes];
    });
  });
}"""


class Server(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Run:
    def __init__(self, browser, url, capture, fallback=False):
        self.capture = capture
        self.failures, self.requests = [], []
        self.checks, self.peak, self.css = 0, 0, 0
        self.dpr = 1 if fallback else 2
        p = self.page = browser.new_page(viewport=dict(zip(("width", "height"), DESKTOP)),
                                        device_scale_factor=self.dpr, reduced_motion="reduce")
        p.set_default_timeout(10000)
        # Enable chooser interception before the first keyboard interaction.
        self.choosers = []
        p.on("filechooser", lambda picker: self.choosers.append(picker))
        p.add_init_script("(" + MONITOR + ")()")
        p.on("request", lambda r: self.requests.append((r.method, r.url)) if r.url.startswith("http") else None)
        for event in ("pageerror", "download", "websocket", "requestfailed"):
            p.on(event, lambda _, name=event: self.failures.append(name))
        p.on("console", lambda msg: self.failures.append(msg.text[:100])
             if msg.type == "error" or "private-fixture" in msg.text else None)
        p.goto(url, wait_until="networkidle")
        self.ready("CSS fallback" if fallback else "WebGL 2")
        assert p.get_by_role("slider").count() == 13
        assert p.locator('[aria-label="Material preset"] option').count() == 9
        self.origin = url
        self.initial = set(self.requests)

    def ready(self, status=None, reference=False):
        p = self.page
        p.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))")
        if status:
            p.wait_for_function("s=>document.querySelector('[role=status]').textContent===s", arg=status)
        if reference:
            p.wait_for_function("()=>document.querySelector('iframe')?.contentDocument?.querySelector('canvas')?.samples")
        assert p.evaluate("document.documentElement.scrollWidth===innerWidth")
        assert not self.failures, self.failures

    def click(self, *names):
        for name in names:
            self.page.get_by_role("button", name=name, exact=True).click()

    def fit(self, mode, x, y):
        self.click(mode)
        for axis, value in (("Horizontal", x), ("Vertical", y)):
            self.page.get_by_label(axis + " position").fill(str(value))
        self.page.evaluate("scrollTo(0,0)")
        self.page.mouse.move(1, 1)
        self.page.evaluate("document.activeElement.blur()")
        self.ready()

    def preset(self, name):
        self.page.get_by_label("Material preset").select_option(name)

    def size(self, size):
        self.page.set_viewport_size(dict(zip(("width", "height"), size)))
        self.page.evaluate("scrollTo(0,0)")
        self.ready()

    def shot(self, name, part=None):
        self.ready()
        if self.capture:
            p = self.page
            p.mouse.move(1, 1)
            p.evaluate("document.activeElement.blur();scrollTo(0,0)")
            opts = dict(path=CAPTURES / (name + ".jpg"), quality=95, type="jpeg", scale="css")
            if part:
                p.locator(part).screenshot(**opts)
            else:
                p.screenshot(full_page=True, **opts)

    def upload(self, shape, ramp=False, method="picker"):
        p = self.page
        w, h, mime = SHAPES[shape]
        data = p.evaluate(GENERATE, [w, h, mime, ramp])
        name = "private-fixture." + mime.split("/")[1]
        before = p.locator(".km-scenes button").last.evaluate("e=>e.firstElementChild.style.backgroundImage")
        count = len(self.requests)
        if method == "drop":
            p.evaluate("""([name, type, data])=>{
              const bytes=Uint8Array.from(atob(data),v=>v.charCodeAt(0));
              const dt=new DataTransfer();
              dt.items.add(new File([bytes],name,{type}));
              const stage=document.querySelector('.km-stage');
              for(const kind of ['dragover','drop']){
                const e=new DragEvent(kind,{dataTransfer:dt,bubbles:true,cancelable:true});
                if(stage.dispatchEvent(e)) throw Error('Default drop action still enabled');
              }
            }""", [name, mime, data])
        else:
            file = dict(name=name, mimeType=mime, buffer=base64.b64decode(data))
            if method == "keyboard":
                for _ in range(46):
                    p.keyboard.press("Tab")
                    if p.evaluate("document.activeElement.matches('.km-import:focus-visible')"):
                        break
                else:
                    raise AssertionError("Keyboard did not reach Import")
                with p.expect_file_chooser() as picker:
                    p.keyboard.press("Space" if self.choosers else "Enter")
                assert picker.value == self.choosers[-1]
                picker.value.set_files(file)
            else:
                p.locator("input[type=file]").set_input_files(file)
        p.wait_for_function("""prev=>{
          const last=document.querySelector('.km-scenes button:last-child');
          return last.textContent==='Custom' && last.ariaPressed==='true' &&
            last.firstElementChild.style.backgroundImage!==prev
        }""", arg=before)
        assert p.get_by_text(f"{w} × {h} px", exact=False).count() == 1
        self.ready()
        assert len(self.requests) == count, self.requests[count:]
        assert not p.locator("input[type=file]").input_value()
        assert "private-fixture" not in p.content()

    def sample(self, frame, shape, mode, x, y, original):
        """Independent source-to-screen check for real shader output."""
        stage = frame.locator(".km-reference" if original else '[aria-label="Experimental material"]')
        w, h, left, top, cw, ch, samples = stage.evaluate("""s=>{
          const c=s.querySelector('canvas'), a=s.getBoundingClientRect(), b=c.getBoundingClientRect();
          return [a.width,a.height,b.left-a.left,b.top-a.top,b.width,b.height,c.samples];
        }""")
        iw, ih, _ = SHAPES[shape]
        scale = (max if mode == "Cover" else min)(w / iw, h / ih)
        sw, sh = iw * scale, ih * scale
        dx, dy = (w-sw)*x/100, (h-sh)*y/100

        def color(px, py, alpha):
            if not (dx <= px < dx+sw and dy <= py < dy+sh):
                return [0, 0, 0, 0] if alpha < 1 else SLATE + [255]
            # The original adds 0.06 * smoothstep(-1.5,-0.5,-sdf) inside
            # the pane, then premultiplies by the landing layer's 0.83.
            bevel = 255 * .06 if alpha < 1 else 0
            rgb = (15+230*(px-dx)/sw, 15+230*(py-dy)/sh, 176)
            return [round((v+bevel)*alpha) for v in rgb] + [round(255*alpha)]

        for i, (px, py, *actual) in enumerate(samples):
            if not original and i == 4:
                assert actual == [0]*4
                continue
            if not original:
                t = min(px, cw-px, py, ch-py) / 38
                distance = 18*(1-t*t*(3-2*t))**1.8
                nx, ny = [(-1, 0), (1, 0), (0, -1), (0, 1)][i]
                px, py = px + distance*nx, py + distance*ny
            expected = color(left + px, top + py, .83 if original else 1)
            diff = max(abs(a-b) for a, b in zip(actual, expected))
            assert diff <= 6, (shape, mode, x, y, original, i, (w, h), actual, expected)
            self.checks += 1
            self.peak = max(self.peak, diff)

        # Independent native CSS samples below the pane, outside the shader.
        shot = Image.open(io.BytesIO(stage.screenshot(scale="css")))
        row = round(h-22)
        for col in [round(w*f) for f in (.15, .42, .68, .87)]:
            if min(abs(col-dx), abs(col-dx-sw), abs(row-dy), abs(row-dy-sh)) < 2:
                continue
            expected = color(col+.5, row+.5, 1)
            actual = shot.getpixel((col, row))
            self.css += 1
            assert max(abs(a-b) for a, b in zip(actual, expected)) <= 6, (
                "CSS", shape, mode, original, x, y, actual, expected)

    def matrix(self):
        p = self.page
        self.click("Text")
        self.preset("Bend only")
        for shape in SHAPES:
            self.upload(shape, ramp=True)
            for view in ("Lab", "Compare"):
                self.click(view)
                for size in (DESKTOP, NARROW):
                    self.size(size)
                    for fit in ("Cover", "Contain"):
                        for x, y in ((0, 100), (50, 50), (100, 0)):
                            self.fit(fit, x, y)
                            self.ready("WebGL 2", reference=view == "Compare")
                            self.sample(p, shape, fit, x, y, False)
                            if view == "Compare":
                                self.sample(p.frames[1], shape, fit, x, y, True)
            print("Aligned", shape, "cumulative readbacks", self.checks, "max channel error", self.peak)
        assert self.checks == 468
        print("CSS samples", self.css, "transparent center checks", 72)
        self.click("Reset")
        self.size(DESKTOP)
        assert p.evaluate("audit.urls.length === 0 && audit.created === audit.revoked")

    def check_privacy(self):
        p = self.page
        assert all(method == "GET" and url.startswith(self.origin) and
                   ((method, url) in self.initial or url == self.origin + "index.html?reference=1")
                   for method, url in self.requests), self.requests
        for frame in p.frames:
            assert frame.evaluate("!audit.writes && !audit.beacons && !localStorage.length && !sessionStorage.length")
        assert not self.failures, self.failures
        print("Observed HTTP traffic", len(self.requests), "local GETs, only static lab assets")
        p.close()

    def variants(self):
        """Real decoders with oriented, progressive, lossless and extended headers."""
        p = self.page
        self.click("Text")
        self.preset("Bend only")
        size = SHAPES["portrait"]
        data = base64.b64decode(p.evaluate(GENERATE, [*size, True]))
        source = Image.open(io.BytesIO(data)).convert("RGB")
        exif = Image.Exif()
        exif[274] = 6
        for mime, raster, options in [
            ("jpeg", source.transpose(Image.Transpose.ROTATE_90), dict(quality=97, exif=exif)),
            ("jpeg", source, dict(quality=95, progressive=True)),
            ("webp", source, dict(lossless=True)),
            ("webp", source, dict(quality=97, exif=Image.Exif().tobytes())),
        ]:
            stream = io.BytesIO()
            raster.save(stream, format=mime, **options)
            previous = p.evaluate("audit.urls[0] || null")
            p.locator("input[type=file]").set_input_files(dict(
                name="private-fixture."+mime, mimeType="image/"+mime, buffer=stream.getvalue()))
            p.wait_for_function("""url=>audit.urls.length===1 && audit.urls[0]!==url &&
                                 document.querySelector('.km-import').getAttribute('aria-busy')==='false'""",
                                arg=previous)
            assert p.get_by_text("720 × 1200 px", exact=False).count() == 1
            self.click("Compare")
            for fit, x, y in (("Cover", 100, 25), ("Contain", 80, 50)):
                self.fit(fit, x, y)
                self.ready("WebGL 2", reference=True)
                self.sample(p, "portrait", fit, x, y, False)
                self.sample(p.frames[1], "portrait", fit, x, y, True)
            self.click("Lab")
        assert self.checks == 468 + 72
        print("PASS JPEG rotation / progressive and WebP lossless / extended, max channel error", self.peak)
        for mime in ("png", "webp"):
            stream = io.BytesIO()
            source.save(stream, format=mime, save_all=True, duration=100, loop=0,
                        append_images=[source.transpose(Image.Transpose.FLIP_TOP_BOTTOM)])
            p.locator("input[type=file]").set_input_files(dict(
                name="private-fixture."+mime, mimeType="image/"+mime, buffer=stream.getvalue()))
            p.get_by_role("alert").filter(has_text="Animated").wait_for()
            assert p.evaluate("audit.urls.length===1")
        self.click("Reset")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===0")
        print("PASS animated PNG and WebP rejection")

    def keyboard(self):
        p = self.page
        self.upload("landscape", method="drop")
        controls = p.locator("button:enabled, textarea:enabled, select:enabled, input:enabled:not([type=file])")
        visible = """e=>{
          const b=e.getBoundingClientRect();
          return e.matches(':focus-visible') && e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));
        }"""
        for viewport in (DESKTOP, NARROW, (320, 680), (960, 660)):
            self.size(viewport)
            for view, expected in (("Lab", 41), ("Compare", 44)):
                self.click(view)
                self.ready("WebGL 2", reference=view == "Compare")
                assert controls.count() == expected
                for reverse in (False, True):
                    p.evaluate("scrollTo(0,0)")
                    order = list(range(expected))
                    if reverse:
                        order.reverse()
                    controls.nth(order[0]).focus()
                    for index in order[1:]:
                        p.keyboard.press("Shift+Tab" if reverse else "Tab")
                        assert controls.nth(index).evaluate(visible), (viewport, view, index, reverse)
        self.click("Reset")
        self.size(DESKTOP)
        print("PASS Tab and Shift+Tab through 41 Lab and 44 Compare controls at four viewport sizes")

    def interactions(self):
        p = self.page
        print(p.locator("canvas").evaluate("""c=>{
          const gl=c.getContext('webgl2'), ext=gl.getExtension('WEBGL_debug_renderer_info');
          return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)
        }"""))
        self.upload("landscape", method="keyboard")
        self.preset("Tilt study")
        self.click("Light", "Idle", "Focus", "Composing", "Dark")
        p.get_by_label("Sample message").fill("Which edge catches the last light?")
        self.fit("Cover", 80, 25)
        self.shot("landscape-cover")
        metrics = """()=>[...document.querySelectorAll('button,input,textarea,select,.km-pane')].map(e=>{
          const b=e.getBoundingClientRect();
          return [b.x,b.y,b.width,b.height,getComputedStyle(e).font,e.style.transform];
        })"""
        geometry = p.evaluate(metrics)
        before = p.evaluate("audit.uploads")
        self.fit("Contain", 0, 100)
        self.fit("Cover", 100, 0)
        assert p.evaluate(metrics) == geometry
        p.get_by_label("Vertical position").press("End")
        assert p.get_by_label("Vertical position").input_value() == "100"
        self.click("Reset position")
        assert all(p.get_by_label(axis+" position").input_value() == "50" for axis in ("Horizontal","Vertical"))
        assert p.get_by_label("Material preset").input_value() == "Tilt study"
        assert p.get_by_label("Sample message").input_value() == "Which edge catches the last light?"
        assert p.evaluate("audit.uploads") == before
        self.upload("portrait", method="drop")
        self.fit("Contain", 70, 50)
        self.shot("portrait-contain")
        self.click("Compare")
        self.ready(reference=True)
        for i in range(9):
            self.upload(list(SHAPES)[i % 3], method="picker" if i else "keyboard")
            self.ready("WebGL 2", reference=True)
            assert p.evaluate("audit.urls.length===2 && audit.textures-audit.deleted===1")
        assert len(self.choosers) == 2
        for frame in p.frames:
            stats = frame.evaluate("()=>[audit.created,audit.revoked,audit.textures,audit.deleted]")
            print("URLs created / revoked and textures created / deleted", stats)
            assert stats[2]-stats[3] == 1
        self.fit("Cover", 50, 25)
        self.ready(reference=True)
        self.shot("square-compare")
        self.click("Original")
        self.ready("Original layer", reference=True)
        assert p.locator("aside input:enabled").count() == 0
        assert p.get_by_label("Horizontal position").is_enabled()
        self.fit("Contain", 0, 100)
        self.ready(reference=True)
        self.click("Lab")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===1")
        saved = p.evaluate("audit.urls[0]")
        bad = base64.b64decode(p.evaluate(GENERATE, [40, 40, "image/png", True]))[:33]
        p.evaluate("""()=>{
          const dt=new DataTransfer();
          dt.items.add(new File([new Uint8Array(20*1024*1024+1)],'private-fixture.png',{type:'image/png'}));
          document.querySelector('.km-stage').dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true}));
        }""")
        p.get_by_role("alert").filter(has_text="20 MiB").wait_for()
        assert p.evaluate("audit.urls") == [saved]
        for payload, reason in ((bad, "decoded"), (b"not a PNG", "decoded"),
                                (bad[:16]+(8193).to_bytes(4, "big")+bad[20:], "8192 px")):
            p.locator("input[type=file]").set_input_files(dict(
                name="private-fixture.png", mimeType="image/png", buffer=payload))
            p.get_by_role("alert").filter(has_text=reason).wait_for()
            self.ready("WebGL 2")
            assert p.evaluate("audit.urls") == [saved]
            assert p.get_by_role("button", name="Custom").get_attribute("aria-pressed") == "true"
            assert p.get_by_label("Horizontal position").input_value() == "0"
        assert "too large" in p.get_by_role("alert").inner_text()
        self.shot("invalid")
        p.evaluate("""()=>{window.loss=document.querySelector('.km-experiment canvas')
          .getContext('webgl2').getExtension('WEBGL_lose_context');loss.loseContext()}""")
        self.ready("CSS fallback")
        self.upload("landscape")
        self.fit("Contain", 50, 90)
        p.evaluate("loss.restoreContext()")
        self.ready("WebGL 2")
        self.size(NARROW)
        self.fit("Cover", 80, 50)
        self.shot("narrow-cover", ".km-stage")
        self.click("Compare")
        self.fit("Contain", 50, 80)
        self.ready(reference=True)
        self.shot("narrow-contain", ".km-stage")
        client = p.context.new_cdp_session(p)
        self.size(DESKTOP)
        self.ready(reference=True)
        client.send("Emulation.setEmulatedMedia", {
            "features": [{"name": "prefers-reduced-transparency", "value": "reduce"}]})
        self.ready("Reduced transparency")
        p.frame_locator("iframe").locator('[data-solid="true"]').wait_for()
        assert all(frame.locator("canvas").count() == 0 for frame in p.frames)
        assert p.get_by_label("Rendering").is_disabled()
        assert p.evaluate("audit.urls.length===1")
        self.shot("reduced")
        client.send("Emulation.setEmulatedMedia", {"features": []})
        self.ready("WebGL 2", reference=True)
        self.click("Remove wallpaper")
        self.ready("WebGL 2", reference=True)
        assert p.evaluate("audit.urls.length===0")
        self.click("Lab")
        for name in ("Dawn", "Interference", "Grid", "Dusk"):
            self.click(name)
            self.ready("WebGL 2")
        self.upload("portrait")
        self.click("Reset")
        self.ready("WebGL 2")
        assert p.evaluate("audit.urls.length===0 && audit.created===audit.revoked")
        assert p.get_by_role("button", name="Dusk").get_attribute("aria-pressed") == "true"
        assert p.get_by_label("Material preset").input_value() == "Balanced"
        assert p.get_by_label("Sample message").input_value() == "How does the light change along the ridge?"
        print("PASS picker, drop, draft, geometry, recovery, replacement, reduction and reset")

    def fallback(self):
        p = self.page
        self.upload("portrait", method="drop")
        self.fit("Cover", 50, 72)
        self.ready("CSS fallback")
        assert p.get_by_label("Roll", exact=True).is_disabled()
        assert p.get_by_label("Smoke", exact=True).is_enabled()
        p.get_by_label("Sample message").fill("The image and draft remain editable without WebGL.")
        self.shot("css-fallback")
        p.get_by_label("Rendering").select_option("No WebGL")
        self.click("Compare")
        self.fit("Contain", 20, 50)
        p.frame_locator("iframe").locator(".km-pane").wait_for()
        assert all(frame.locator("canvas").count() == 0 for frame in p.frames)
        assert all(frame.evaluate("audit.draws===0") for frame in p.frames)
        self.click("Reset")
        self.ready("CSS fallback")
        assert p.evaluate("audit.urls.length===0")
        print("PASS disabled WebGL and explicit CSS selection")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    if args.capture:
        CAPTURES.mkdir(exist_ok=True)
    assert (DIST / "index.html").is_file()
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Server, directory=str(DIST))) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        with sync_playwright() as pw:
            for fallback in (False, True):
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True,
                                             args=["--disable-webgl"] if fallback else [])
                print("Chromium", browser.version, "fallback" if fallback else "WebGL 2")
                run = Run(browser, url, args.capture, fallback)
                if fallback:
                    run.fallback()
                else:
                    run.interactions()
                    run.keyboard()
                    run.matrix()
                    run.variants()
                run.check_privacy()
                browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
