// Fixed-size SVG sources keep CSS, the comparison texture and the lab on
// the same cover crop. No asset fetch, random seed or animation clock.
function artwork(content: string) {
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1000" viewBox="0 0 1600 1000">' + content + "</svg>";
  return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
}

function repeat(count: number, paint: (n: number) => string) {
  return Array.from({ length: count }, (_, i) => paint(i)).join("");
}

function coast(day: boolean) {
  const sky = day ? ["#9cd5e9", "#fff4df", "#ffbf99"] : ["#1b2354", "#92679d", "#ffc28a"];
  const ridges = day ? ["#ebb9af", "#d89184", "#ae7181", "#775675", "#513c61"]
    : ["#bd7795", "#7c5684", "#4a416f", "#232f58", "#101932"];
  const water = day ? ["#ffe6c6", "#80b7ce"] : ["#ee9e93", "#23255b"];
  const ridge = (n: number, fill: string) => {
    const offset = n * 123;
    const points = repeat(401, (i) => {
      const x = i * 4;
      const t = x + offset;
      const y = 335 + 62 * n + 97 * Math.sin(x / 356 + n * 1.38)
        + 39 * Math.sin(t / 116) + 14 * Math.sin(t / 34) + 4 * Math.sin(t / 7) + 1.7 * Math.cos(t * 4);
      return "L" + x + " " + Math.round(y);
    });
    return `<path fill="${fill}" d="M0 705${points} V705 Z"/>`;
  };
  return artwork(`
    <defs>
      <linearGradient id="sky" x2="0" y2="1">
        <stop stop-color="${sky[0]}"/><stop offset=".35" stop-color="${sky[1]}"/>
        <stop offset=".64" stop-color="${sky[2]}"/>
      </linearGradient>
      <radialGradient id="halo">
        <stop stop-color="#fff4c5" stop-opacity=".72"/><stop offset="1" stop-color="#ffba90" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="sea" x2="0" y2="1">
        <stop stop-color="${water[0]}"/><stop offset="1" stop-color="${water[1]}"/>
      </linearGradient>
    </defs>
    <rect width="1600" height="1000" fill="url(#sky)"/>
    <circle cx="1080" cy="302" r="546" fill="url(#halo)"/>
    <circle cx="1080" cy="302" r="126" fill="#fff4cf"/>
    ${repeat(85, i => `<circle cx="${(i * 491) % 1600}" cy="${(i * 63) % 312}" r="${i % 3 * .55 + .6}" fill="white" opacity=".72"/>`)}
    ${repeat(5, i => ridge(i, ridges[i]))}
    <rect y="686" width="1600" height="314" fill="url(#sea)"/>
    ${repeat(210, i => {
      const x = (i * 163) % 1650 - 85;
      const y = 687 + (i * 71) % 314;
      return `<path stroke="${Math.abs(x - 1040) < (y - 540) * .42 ? "#ffecab" : ridges[3]}" opacity=".55" stroke-width="${i % 4 + 1}" d="M${x} ${y} h${9 + i % 99}"/>`;
    })}
    <path fill="${ridges[4]}" d="M0 584L195 677 261 682 388 724 494 743 723 838 812 850 935 891 1005 894 1240 1000H0Z"/>
    <path fill="${day ? "#322e51" : "#0b1126"}" d="M1600 687L1525 699 1432 749 1367 758 1183 845 1120 851 870 961 550 1000H1600Z"/>
  `);
}

const interference = artwork(`
  <defs>
    <linearGradient id="ribbon" x1="0" y1="0" x2="1" y2=".35">
      <stop stop-color="#335de0"/><stop offset=".24" stop-color="#8cece3"/>
      <stop offset=".41" stop-color="#fbffd5"/><stop offset=".62" stop-color="#ff8353"/>
      <stop offset=".83" stop-color="#e159aa"/><stop offset="1" stop-color="#6a5aed"/>
    </linearGradient>
  </defs>
  <rect width="1600" height="1000" fill="#100f24"/>
  <g fill="none" stroke="url(#ribbon)">
    ${repeat(112, i => `<path stroke-width="${2 + i % 9 * .65}" d="M-80 ${i * 12 - 260} C360 ${i * 9 + 660}, 540 ${i * 11 - 510}, 867 ${i * 12 - 20} S1450 ${i * 5 - 60}, 1740 ${i * 11 - 180}"/>`)}
  </g>
`);

// Transparent gaps expose the backing. The single-pixel and bold strokes
// make coherent displacement and separated RGB samples distinguishable.
const grid = artwork(`
  <defs>
    <pattern id="grid" width="100" height="100" patternUnits="userSpaceOnUse">
      <path stroke="#9fb7d1" opacity=".65" fill="none" stroke-width="1" d="M25 0V100 M50 0V100 M75 0V100 M0 25H100 M0 50H100 M0 75H100"/>
      <path stroke="#ffffff" stroke-width="4" d="M0 0H100 M0 0V100"/>
      <circle cx="50" cy="50" r="3" fill="#ffffff"/>
    </pattern>
  </defs>
  <rect width="1600" height="1000" fill="url(#grid)"/>
  <path stroke="#ff9465" stroke-width="5" d="M800 0V1000 M0 500H1600"/>
  <circle cx="800" cy="500" r="330" fill="none" stroke="#67e1e8" stroke-width="6"/>
`);

export const scenes = {
  Dusk: coast(false),
  Dawn: coast(true),
  Interference: interference,
  Grid: grid,
};
export type Scene = keyof typeof scenes;
