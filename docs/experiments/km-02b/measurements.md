# Rendering cost in Cloud

Chromium 156.0.8078.79 reported ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver). This is a software-rendered
browser trial. Hardware GPU performance is unmeasured.

| CSS viewport | Specimen | Drawing buffer | Draws per change | Submit median | Submit p95 | Sync median | Sync p95 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1366 × 768 | Chat composer | 1380 × 304 | 1 | 1.30 | 2.10 | 17.85 | 24.60 |
| 1366 × 768 | Workspace | 1380 × 638 | 6 | 1.30 | 2.20 | 24.55 | 30.80 |
| 390 × 844 | Chat composer | 660 × 304 | 1 | 1.10 | 1.60 | 9.65 | 12.00 |
| 390 × 844 | Workspace | 660 × 610 | 6 | 1.20 | 2.00 | 13.90 | 18.90 |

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
