// Evaluate the original UI with a minimal DOM and no network or WebGL.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const app = new vm.Script(fs.readFileSync(__dirname + '/../app.js', 'utf8'));
const data = JSON.parse(fs.readFileSync('data.js', 'utf8').slice(12, -2));
for (const [year, values, title, count, alerts] of JSON.parse(fs.readFileSync(0, 'utf8'))) {
    data.yr = year;
    data.alerts = alerts;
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
    assert.equal((dom.tl.innerHTML.match(/class="tr"/g) || []).length, 8);
    assert.equal((dom.tl.innerHTML.match(/data-on="true"/g) || []).length, count);
    const status = {normal: '平常', watch: '觀察', escalate: '升級'}[alerts.state];
    assert.equal(dom.state.textContent, status);
    assert.equal(dom['home-state'].textContent, status);
    assert.equal(dom.pending.textContent, alerts.pending ? '航班與空域待人工確認' : '');
    assert.equal(dom.reason.textContent.includes('直接升級'), alerts.direct.length > 0);
    if (alerts.lines.jwc.on) assert.match(dom.tl.innerHTML, /名單列入台灣/);
    assert.equal(dom.lit.textContent, count, JSON.stringify(values));
}
