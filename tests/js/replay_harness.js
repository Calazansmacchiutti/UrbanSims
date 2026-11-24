// Roda o JavaScript do replay num DOM falso e imprime os contadores em JSON, para o pytest comparar.
const fs = require("fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const times = JSON.parse(process.argv[3]);
const js = html.match(/<script>([\s\S]*)<\/script>/)[1];
const els = {};
const ctx = new Proxy({}, { get: (t, k) => (k in t ? t[k] : () => {}), set: (t, k, v) => { t[k] = v; return true; } });
function mkEl(id) {
  const kids = {};
  return {
    id, textContent: "", innerHTML: "", value: "2", style: {}, clientWidth: 500, width: 0, height: 0, className: "",
    children: [], appendChild(c) { this.children.push(c); },
    querySelector(sel) { return kids[sel] || (kids[sel] = mkEl(sel)); },
    getContext() { return ctx; }, addEventListener() {},
  };
}
global.document = { getElementById: (id) => els[id] || (els[id] = mkEl(id)), createElement: (t) => mkEl(t), documentElement: {} };
global.getComputedStyle = () => ({ getPropertyValue: () => "#123456" });
global.window = { devicePixelRatio: 1, addEventListener() {}, matchMedia: () => ({ addEventListener() {} }) };
global.requestAnimationFrame = () => {};
const out = [];
eval(js + `
for (const tt of times) {
  t = tt; render();
  out.push(runs.map((v) => ({
    wait: Number(v.stat("wait").textContent), served: Number(v.stat("served").textContent),
    aband: Number(v.stat("aband").textContent), busy: Number(v.stat("busy").textContent.split("/")[0]),
  })));
}
console.log(JSON.stringify({ panels: els.panels.children.length, curves: els.curves ? els.curves.children.length : 0, out }));
`);
