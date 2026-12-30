// Evaluate the original UI with a minimal DOM and no network or WebGL.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const app = new vm.Script(fs.readFileSync(__dirname + '/../app.js', 'utf8'));
const data = JSON.parse(fs.readFileSync('data.js', 'utf8').slice(12, -2));
for (const [year, values, title, count] of JSON.parse(fs.readFileSync(0, 'utf8'))) {
    data.yr = year;
    for (const [k, v] of Object.entries(values)) data.s[k].v = v;
    const dom = {};
    const document = {
        querySelectorAll: () => [], querySelector: () => null,
        getElementById: id => dom[id] ??= {style: {}, addEventListener() {}, setAttribute() {}}
    };
    app.runInNewContext({
        document, window: {DATA: data}, matchMedia: () => ({matches: true}),
        ResizeObserver: class { observe() {} }
    });
    assert.equal(dom.h1.innerHTML.replace(/<[^>]+>/g, '').replace(/。$/, ''), title, String(year));
    assert.equal(dom.lit.textContent, count, JSON.stringify(values));
}
