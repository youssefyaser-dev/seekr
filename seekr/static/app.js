const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let timer, active = {};
$('theme').onclick = () => { const r = document.documentElement; const d = (r.dataset.theme || (matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light')) === 'dark'; r.dataset.theme = d ? 'light' : 'dark'; };
async function search() {
  const base = $('q').value.trim(); if (!base) { $('results').innerHTML = ''; $('facets').innerHTML = ''; return; }
  const q = base + Object.entries(active).map(([k, v]) => ` ${k}:${v}`).join('');
  const r = await fetch('/api/search?limit=20&q=' + encodeURIComponent(q)); const d = await r.json();
  if (!r.ok) { $('results').innerHTML = `<div class="empty">${esc(d.error)}</div>`; return; }
  $('results').innerHTML = d.total ? `<div class="info">${d.total} result${d.total === 1 ? '' : 's'}</div>` + d.hits.map((h) => `<div class="res"><h2><a href="#">${esc(h.title)}</a></h2><div class="m"><span class="tag">${esc(h.meta.category || '')}</span><span>score ${h.score}</span></div><p>${h.snippet}</p></div>`).join('') : '<div class="empty">No results. Try fewer words or remove a filter.</div>';
  $('facets').innerHTML = Object.entries(d.facets).filter(([k, v]) => Object.keys(v).length && k === 'category').map(([k, v]) => `<section><h3>${esc(k)}</h3>${Object.entries(v).map(([n, c]) => `<div class="f ${active[k] === n ? 'on' : ''}" data-k="${k}" data-v="${esc(n)}">${esc(n)}<span>${c}</span></div>`).join('')}</section>`).join('');
  document.querySelectorAll('.f').forEach((f) => f.onclick = () => { if (active[f.dataset.k] === f.dataset.v) delete active[f.dataset.k]; else active[f.dataset.k] = f.dataset.v; search(); });
}
$('q').oninput = () => { clearTimeout(timer); timer = setTimeout(search, 150); suggest(); };
async function suggest() {
  const last = $('q').value.split(/\s+/).pop().replace(/^[+-]/, ''); const box = $('sug');
  if (last.length < 2) { box.hidden = true; return; }
  const d = await (await fetch('/api/suggest?q=' + encodeURIComponent(last))).json();
  box.hidden = !d.suggestions.length; box.innerHTML = d.suggestions.map((s) => `<div>${esc(s)}</div>`).join('');
  box.querySelectorAll('div').forEach((x) => x.onclick = () => { const p = $('q').value.split(/\s+/); p[p.length - 1] = x.textContent; $('q').value = p.join(' ') + ' '; box.hidden = true; $('q').focus(); search(); });
}
document.querySelectorAll('[data-q]').forEach((a) => a.onclick = (e) => { e.preventDefault(); $('q').value = a.dataset.q; active = {}; search(); });
document.addEventListener('click', (e) => { if (!e.target.closest('.box')) $('sug').hidden = true; });
fetch('/api/stats').then((r) => r.json()).then((s) => { $('meta').insertAdjacentHTML('beforeend', ` <span style="opacity:.8">(${s.documents} documents, ${s.terms.toLocaleString()} terms)</span>`); });
