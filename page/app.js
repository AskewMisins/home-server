// The page. It asks the server for numbers and draws them. Nothing here changes anything without the password.
'use strict';
const HOME = 'https://github.com/AskewMisins/home-server';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const size = b => b >= 1e12 ? (b / 1e12).toFixed(1) + ' TB' : b >= 1e11 ? Math.round(b / 1e9) + ' GB' : b >= 1e8 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.ceil(b / 1e3) + ' kB';
const ram = b => (b / 2 ** 30).toFixed(1) + ' GB';
const ago = t => { const s = (D?.now || Date.now() / 1000) - t; return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' days ago'; };
const long = s => s >= 86400 ? `${Math.floor(s / 86400)} d ${Math.floor(s % 86400 / 3600)} h` : `${Math.floor(s / 3600)} h ${Math.floor(s % 3600 / 60)} min`;
let D = null, S = null, open = null, secret = null, secretAt = 0;

async function ask(path, body) {
  const r = await fetch(path, body ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Dashboard': '1'}, body: JSON.stringify(body)} : {cache: 'no-store'});
  const answer = await r.json();
  if (r.status === 401) { D = null; login(answer.password === false); throw 'login'; }
  return answer;
}
function toast(text, ms = 5000) { const t = $('#toast'); t.textContent = text; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, ms); }

// ── logging in ──
function login(none) {
  closeSheet(); $('#pill').textContent = ''; $('#banner').hidden = true;
  if ($('#pass')) return;
  $('#root').innerHTML = none ? `<div class="login list"><p><b>There is no password yet.</b></p><p>Choose one on the server:</p><pre>python3 dashboard.py --password</pre><div class="btns"><button class="btn primary" data-do="load">I've done that</button></div><p></p></div>`
    : `<form class="login" id="login"><label for="pass">Password</label><input id="pass" type="password" autocomplete="current-password" required><div class="btns"><button class="btn primary">Open</button></div></form>`;
  if (none) return;
  $('#pass').focus();
  $('#login').onsubmit = async e => {
    e.preventDefault();
    try { const r = await ask('/api/login', {password: $('#pass').value}); if (!r.ok) { toast(r.msg); $('#pass').select(); return; } $('#root').innerHTML = ''; $('#toast').hidden = true; load(); } catch { toast("Can't reach the server."); }
  };
}

// ── the front page ──
async function load() {
  try { D = await ask('/api/overview'); $('#banner').hidden = true; }
  catch (e) { if (e !== 'login') { $('#banner').hidden = false; $('#banner').textContent = "Can't reach the server right now." + (D ? ' This is what it looked like ' + ago2() + '.' : ''); } return; }
  load.at = Date.now();
  if (D.ready) draw();
}
const ago2 = () => { const m = Math.round((Date.now() - load.at) / 60000); return m < 2 ? 'just now' : m + ' min ago'; };
function tile(k, v, full, sub, action) {
  const inside = `<div class="k">${k}</div><div class="v">${v}</div>${sub ? `<div class="small">${sub}</div>` : ''}${full != null ? `<div class="bar"><i style="width:${Math.min(100, full)}%;background:var(--${full > 92 ? 'bad' : full > 80 ? 'warn' : 'acc'})"></i></div>` : ''}`;
  return action ? `<button class="tile" data-do="${action}">${inside}</button>` : `<div class="tile">${inside}</div>`;
}
const DOCKER = {running: 'running', off: 'off', hangs: "doesn't answer", missing: 'not installed', 'no permission': 'no permission'};
function draw() {
  const L = D.live, p = $('#pill'), soft = D.containers.filter(c => c.level === 'warn').length + (D.restart ? 1 : 0), n = D.problems.length;
  $('#name').textContent = document.title = D.name;
  p.className = 'pill ' + (n ? 'bad' : soft ? 'warn' : 'ok'); p.textContent = n ? `${n} problem${n > 1 ? 's' : ''}` : soft ? 'Needs a look' : 'All good';
  let h = n ? `<div class="list red" id="problems">${D.problems.map(x => `<div class="row"><span class="dot bad"></span>${esc(x)}</div>`).join('')}</div>` : '';
  h += '<h2>System</h2><div class="grid">' + tile('Processor', Math.round(L.cpu) + '%', L.cpu, `load ${L.load.toFixed(1)} on ${L.cores} cores`)
    + tile('Memory', `${ram(L.ram_used)} of ${ram(L.ram_total)}`, 100 * L.ram_used / L.ram_total, L.swap_total ? `swap ${ram(L.swap_used)} of ${ram(L.swap_total)}` : 'no swap');
  if (L.gpu) h += tile('Graphics card', Math.round(L.gpu.busy) + '%', 100 * L.gpu.used / L.gpu.total, `${ram(L.gpu.used)} of ${ram(L.gpu.total)}${L.gpu.temp != null ? `, ${Math.round(L.gpu.temp)}°` : ''}`);
  const temps = Object.entries(L.temps);
  if (temps.length) h += tile('Hottest', Math.round(Math.max(...temps.map(t => t[1]))) + '°', null, temps.map(([k, v]) => `${esc(k)} ${Math.round(v)}°`).join(', '));
  const there = D.drives.filter(d => d.mounted);
  h += tile('Storage ›', size(there.reduce((a, d) => a + d.free, 0)) + ' free', null, 'tap to see what takes the space', 'storage');
  for (const d of D.drives) h += d.mounted ? tile(esc(d.name), size(d.free) + ' free', 100 * d.used / d.total, `${Math.round(100 * d.used / d.total)}% used of ${size(d.total)}`) : tile(esc(d.name), '<span style="color:var(--bad)">missing</span>', null, esc(d.path));
  h += tile('Running for', long(D.uptime), null, D.restart ? 'an update waits for a restart' : 'no restart needed')
    + tile('Docker', `<span class="dot ${D.docker === 'running' ? 'ok' : 'bad'}" style="display:inline-block;margin-right:7px"></span>${DOCKER[D.docker]}`, null, `${D.containers.filter(c => c.state === 'running').length} containers running`) + '</div>';

  const b = D.backup;
  h += '<h2>Backup</h2><div class="list" id="backup">' + (!b ? '<div class="row small">No backup folder in the settings yet.</div>'
    : `<div class="row"><span class="dot ${b.state}"></span><div>${b.at ? `<b>${esc(b.text || 'Last backup ' + ago(b.at))}</b><div class="small">${new Date(b.at * 1000).toLocaleString([], {weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit'})}, ${size(b.size)}. ${b.count} kept.</div>` : `<b>${esc(b.text)}</b>`}</div></div>`) + '</div>';

  const groups = {};
  for (const c of D.containers) (groups[c.group || ''] ||= []).push(c);
  const many = Object.entries(groups).filter(([g, l]) => g && l.length > 1), rest = D.containers.filter(c => !many.some(([g]) => g === c.group));
  if (D.docker !== 'running') h += `<h2>Containers</h2><div class="list red"><div class="row">Docker: ${DOCKER[D.docker]}. This page still works, because it doesn't run in Docker.</div></div>`;
  const card = c => `<button class="app" data-do="app" data-name="${esc(c.name)}"><span class="dot ${c.level}"></span><span class="txt"><span class="t">${esc(c.name)}</span><span class="d" style="display:block">${esc(c.status)}</span></span><span class="go">›</span></button>`;
  if (rest.length) h += `<h2>Containers</h2><div class="apps">${rest.map(card).join('')}</div>`;
  for (const [g, l] of many) h += `<h2>${esc(g)}</h2><div class="apps">${l.map(card).join('')}</div>`;

  h += '<h2>Last 24 hours</h2><div class="list" id="day">' + (D.events.length ? D.events.slice().reverse().map(e => `<div class="row"><span class="small" style="flex:none;white-space:nowrap">${new Date(e.t * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})}</span><span class="dot ${e.kind === 'done' ? '' : e.kind}"></span>${esc(e.text)}</div>`).join('') : '<div class="row small">Nothing went wrong.</div>') + '</div>';
  h += `<h2>Help</h2><div class="list"><div class="row"><button class="btn primary" data-do="manual">Server manual: checks and fixes</button></div>
    <div class="row small">These buttons ask for your password.</div><div class="row btns"><button class="btn" data-do="ask" data-what="docker-start">Start Docker</button><button class="btn" data-do="ask" data-what="docker-restart">Restart Docker</button><button class="btn danger" data-do="ask" data-what="reboot">Restart the server</button></div></div>`;
  h += `<div class="foot small"><a href="${HOME}/releases" target="_blank" rel="noopener">Version ${esc(D.version)}</a> <button data-do="report">Report a problem</button> <button data-do="logout">Log out</button></div>`;
  const y = scrollY; $('#root').innerHTML = h; scrollTo(0, y);
}

// ── sheets ──
function sheet(html, what) { open = what; const s = $('#sheet'), fresh = s.hidden; s.innerHTML = html; s.hidden = $('#shade').hidden = false; if (fresh) { s.scrollTop = 0; s.focus(); } }
function closeSheet() { open = null; $('#sheet').hidden = $('#shade').hidden = true; }
const CLOSE = '<button class="btn" data-do="close">Close</button>';

async function app(name) {
  const c = D.containers.find(c => c.name === name); if (!c) return;
  const link = Object.entries(D.links).find(([k]) => k === name)?.[1];
  const show = u => sheet(`<h3><span class="dot ${c.level}" style="display:inline-block;margin-right:8px"></span>${esc(c.name)}</h3><div class="small">${esc(c.image)}</div><p>${esc(c.status)}</p>
    <div class="grid">${tile('Processor', u ? esc(u.cpu || '–') : '…')}${tile('Memory', u ? esc(u.memory || '–') : '…')}</div>
    <div class="btns">${/^https?:\/\//.test(link || '') ? `<a class="btn primary" href="${esc(link)}" target="_blank" rel="noopener">Open</a>` : ''}<button class="btn" data-do="logs" data-name="${esc(c.name)}">Logs</button><button class="btn" data-do="ask" data-what="restart" data-name="${esc(c.name)}">Restart</button>${CLOSE}</div>`, 'app ' + name);
  show();
  if (c.state !== 'running') return show({});
  const u = await ask('/api/usage?name=' + encodeURIComponent(name)).catch(() => ({})); if (open === 'app ' + name) show(u);
}
async function logs(name) {
  const frame = t => sheet(`<h3>${esc(name)}</h3><div class="small">The last 120 lines, newest at the bottom</div><pre id="log">${esc(t)}</pre><div class="btns"><button class="btn" data-do="logs" data-name="${esc(name)}">Again</button><button class="btn" data-do="app" data-name="${esc(name)}">Back</button>${CLOSE}</div>`, 'logs ' + name);
  frame('Loading…'); const r = await ask('/api/logs?name=' + encodeURIComponent(name)).catch(() => ({text: "Can't reach the server."}));
  if (open === 'logs ' + name) { frame(r.text); $('#log').scrollTop = 1e9; }
}
async function manual() {
  sheet('<p>Loading…</p>', 'manual'); const r = await ask('/api/manual').catch(() => ({text: "Can't reach the server."}));
  if (open === 'manual') { sheet(`<div class="md">${md(r.text)}</div><div class="btns">${CLOSE}</div>`, 'manual'); $('#sheet').scrollTop = 0; }
}
function md(t) {                           // only what our own manual uses
  const line = l => esc(l).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
  return t.split(/^```\w*\n([\s\S]*?)^```$/m).map((part, i) => i % 2 ? `<pre>${esc(part.trimEnd())}</pre>` : part.split('\n').filter(l => l.trim()).map(l =>
    l.startsWith('# ') ? `<h3>${line(l.slice(2))}</h3>` : l.startsWith('## ') ? `<h2>${line(l.slice(3))}</h2>` : `<p>${l.startsWith('- ') ? '• ' + line(l.slice(2)) : line(l)}</p>`).join('')).join('');
}

// ── storage ──
const COLOURS = ['#338ced', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#e76624', '#00a888', '#eb6263'], GREY = '#8b93a3', FREE = '#2f3542';
const part = (a, b) => { const p = 100 * a / b; return p >= 10 ? Math.round(p) + '%' : p >= .1 ? p.toFixed(1) + '%' : 'under 0.1%'; };
function pie(parts, total, free) {
  const at = (a, r) => `${(120 + r * Math.sin(a)).toFixed(2)} ${(120 - r * Math.cos(a)).toFixed(2)}`; let a = 0, h = '';
  for (const p of parts) {
    const b = a + Math.min(p.bytes / total, .9999) * 2 * Math.PI, big = b - a > Math.PI ? 1 : 0;
    h += `<path d="M${at(a, 116)}A116 116 0 ${big} 1 ${at(b, 116)}L${at(b, 66)}A66 66 0 ${big} 0 ${at(a, 66)}Z" fill="${p.colour}"><title>${esc(p.name)}: ${size(p.bytes)}</title></path>`;
    if (b - a > .36) { const m = (a + b) / 2; h += `<text x="${(120 + 91 * Math.sin(m)).toFixed(1)}" y="${(124 - 91 * Math.cos(m)).toFixed(1)}" text-anchor="middle" font-size="12" font-weight="700" fill="${p.colour === FREE ? '#e8eaef' : '#0b0d11'}">${part(p.bytes, total)}</text>`; }
    a = b;
  }
  return `<svg class="pie" viewBox="0 0 240 240" role="img" aria-label="${parts.map(p => `${esc(p.name)} ${part(p.bytes, total)}`).join(', ')}">${h}<text x="120" y="118" text-anchor="middle" font-size="25" font-weight="700" fill="#e8eaef">${size(free)}</text><text x="120" y="138" text-anchor="middle" font-size="13" fill="#b4bac7">free of ${size(total)}</text></svg>`;
}
function room(d) {
  if (d.left == null) return 'How long there is room: this needs a few days of counting first.';
  if (d.left < 0 || d.left > 3650) return 'It hardly grows, so there is room for years.';
  return `Full in about ${d.left < 14 ? d.left + ' days' : d.left < 60 ? Math.round(d.left / 7) + ' weeks' : d.left < 730 ? Math.round(d.left / 30.4) + ' months' : Math.round(d.left / 365) + ' years'} if it goes on like the last weeks.`;
}
async function storage() {
  if (open !== 'storage') sheet('<h3>Storage</h3><p>Loading…</p>', 'storage');
  S = await ask('/api/storage').catch(() => S); if (open !== 'storage') return;
  const count = `<button class="btn" data-do="count" ${S?.running ? 'disabled' : ''}>${S?.running ? 'Counting…' : 'Count now'}</button>`;
  if (!S?.at) sheet(`<h3>Storage</h3><p>${S?.running ? 'The first count is running. With big drives that takes some minutes.' : 'Nothing has been counted yet. After this it counts by itself every morning.'}</p><div class="btns">${count}${CLOSE}</div>`, 'storage');
  else {
    const ds = S.drives.filter(d => d.mounted), sum = k => ds.reduce((a, d) => a + d[k], 0), total = sum('total'), free = sum('free');
    const groups = S.groups.map((g, i) => ({...g, colour: COLOURS[i] || GREY})), other = total - free - groups.reduce((a, g) => a + g.bytes, 0);
    if (other > total / 500) groups.push({name: 'Everything else', bytes: other, colour: GREY, week: null});
    const big = groups.filter(g => g.colour !== GREY), small = groups.filter(g => g.colour === GREY).reduce((a, g) => a + g.bytes, 0);
    sheet(`<h3>Storage</h3><div class="small">Counted ${ago(S.at)}${S.running ? ', counting again now' : ''}</div>${pie([...big, ...(small ? [{name: 'The rest', bytes: small, colour: GREY}] : []), {name: 'Free', bytes: free, colour: FREE}], total, free)}
      <h2>How long there is room</h2><div class="list" id="room">${S.drives.map(d => `<div class="row" style="display:block"><b>${esc(d.name)}</b>${d.mounted ? `<span style="float:right">${size(d.free)} free</span><div class="bar"><i style="width:${100 * d.used / d.total}%"></i></div><div class="small" style="margin-top:5px">${Math.round(100 * d.used / d.total)}% used of ${size(d.total)}. ${room(d)}</div>` : ' is missing'}</div>`).join('')}</div>
      <h2>What takes the space</h2><div class="blocks">${[...groups, {name: 'Free', bytes: free, colour: FREE}].map(g => `<div class="block" style="--c:${g.colour}"><b>${esc(g.name)}</b><span class="n">${size(g.bytes)}</span><div class="small">${part(g.bytes, total)}${g.week > 5e7 ? `, +${size(g.week)} this week` : ''}</div></div>`).join('')}</div>
      ${S.closed ? `<p class="small">${S.closed} folder${S.closed > 1 ? 's' : ''} couldn't be opened. What's inside counts as "Everything else".</p>` : ''}<div class="btns">${count}${CLOSE}</div>`, 'storage');
  }
  clearTimeout(storage.t); if (S?.running) storage.t = setTimeout(() => open === 'storage' && storage(), 4000);
}

// ── buttons that change something ──
const SURE = {restart: n => `Restart ${n}? It's gone for a few seconds.`, 'docker-start': () => 'Start Docker, with all its containers?', 'docker-restart': () => 'Restart Docker? Every container is gone for a minute or longer.', reboot: () => 'Restart the whole server? Everything is gone for a few minutes.'};
function askFirst(what, name = '') {
  const need = !secret || Date.now() - secretAt > 3e5;
  sheet(`<form id="sure"><h3>Are you sure?</h3><p>${esc(SURE[what](name))}</p>${need ? '<label for="again">Your password</label><input id="again" type="password" autocomplete="current-password" required>' : ''}<div class="btns"><button class="btn primary">Yes</button><button type="button" class="btn" data-do="close">No</button></div></form>`, 'sure');
  $('#again')?.focus();
  $('#sure').onsubmit = async e => {
    e.preventDefault(); const password = need ? $('#again').value : secret; closeSheet(); toast('Working…', 12e4);
    try { const r = await ask('/api/do', {what, name, password}); if (r.password) secret = null; else { secret = password; secretAt = Date.now(); } toast(r.msg, 8000); setTimeout(load, 1500); }
    catch (x) { if (x !== 'login') toast("Can't reach the server."); }
  };
}
async function report() {
  const a = await ask('/api/about').catch(() => ({}));
  const text = `Version: ${a.version}\nLinux: ${a.linux}\nPython: ${a.python}\nDocker: ${a.docker}, ${a.containers} containers\nBrowser: ${navigator.userAgent}\n\nWhat went wrong:\n`;
  sheet(`<h3>Report a problem</h3><p>This is everything in the report. No names, addresses or logs. It isn't sent anywhere: copy it, open the page on GitHub, and write what happened.</p><pre id="rep">${esc(text)}</pre><div class="btns"><button class="btn primary" data-do="copy">Copy</button><a class="btn" href="${HOME}/issues/new" target="_blank" rel="noopener">Open GitHub</a>${CLOSE}</div><p class="small">Found a weak spot that others could misuse? <a href="${HOME}/security" target="_blank" rel="noopener" style="color:inherit">Tell me in private.</a></p>`, 'report');
}
async function copy() {
  const text = $('#rep').textContent;
  try { await navigator.clipboard.writeText(text); }                      // only works on https
  catch { const r = document.createRange(); r.selectNodeContents($('#rep')); getSelection().removeAllRanges(); getSelection().addRange(r); if (!document.execCommand('copy')) return toast('Hold the text to copy it.'); }
  toast('Copied.');
}
const DO = {load, storage, manual, report, copy, close: closeSheet, app: b => app(b.name), logs: b => logs(b.name), ask: b => askFirst(b.what, b.name),
  count: async () => { const r = await ask('/api/count', {}); toast(r.msg); storage(); }, logout: async () => { await ask('/api/logout', {}).catch(() => {}); secret = null; load(); }};
document.addEventListener('click', e => { const b = e.target.closest('[data-do]'); if (b) DO[b.dataset.do](b.dataset); else if (e.target.id === 'shade') closeSheet(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSheet(); });
setInterval(() => { if (document.visibilityState === 'visible' && D && !open) load(); }, 4000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && D) load(); });
load();
