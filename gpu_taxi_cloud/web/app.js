'use strict';
const $ = id => document.getElementById(id);
let S = null, lang = 'en', sel = null, group = null, tab = 'general', way = 'unsloth', showAll = false, clientError = '';
let offline = false, phaseBefore = '';
let login = null, codeMode = false, terms = false, mine = null, linkOpenedAt = 0;
const drawn = {};

const t = (key, vars = {}) => (STRINGS[lang][key] ?? key).replace(/\{(\w+)\}/g, (_, k) => vars[k]);
const num = (n, d = 2) => Number(n).toLocaleString(lang, { minimumFractionDigits: d, maximumFractionDigits: d });
const gb = n => Number(n).toLocaleString(lang, { maximumFractionDigits: 1 });
/* Clocks run here between one answer of the server and the next, so every second is shown */
const anchors = {};
function live(key, seconds, way = 1) {
  const now = performance.now() / 1000, real = seconds + way * (now - S.at);
  if (!(Math.abs(way * now + anchors[key] - real) < 1.2)) anchors[key] = real - way * now;
  return Math.max(0, way * now + anchors[key]);
}
const clock = s => [s / 3600, s / 60 % 60, s % 60].map(v => String(Math.floor(v)).padStart(2, '0')).join(':');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const link = (href, key, cls = '') => `<a class="btn ${cls}" href="${esc(href)}" target="_blank" rel="noopener">${t(key)}</a>`;
const TAXI = '<svg class="taxi" aria-hidden="true"><use href="#taxi"/></svg>';

/* Redraw a region only when its data changed, so focus and scroll survive polling */
function draw(key, data, fn) {
  const sig = JSON.stringify([lang, data]);
  if (drawn[key] !== sig) { drawn[key] = sig; fn(); }
}

async function post(path, body = {}) {
  const r = await fetch('/api/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!data.ok) throw new Error(data.message);
  return data;
}
async function act(path, body) {
  let result = null;
  clientError = '';
  const job = post(path, body);
  setTimeout(poll, 150);
  try { result = await job; } catch (e) { clientError = e.message; }
  await poll();
  return result;
}
async function copy(btn, text) {
  await navigator.clipboard.writeText(text);
  btn.textContent = t('copied');
  setTimeout(() => { btn.textContent = t(btn.dataset.label || 'copy'); }, 1400);
}

/* ---- selection ---- */
const model = () => S.models.find(m => m.id === sel.model_id) || S.models[0];
const gpuById = id => S.gpus.find(g => g.id === id);
const fits = (g, m) => m.vram_gb + 1 <= g.vram;
const isOn = () => !!S.session || S.phase === 'starting' || S.phase === 'stopping';

function autoOrder(kind) {
  const m = model();
  const pool = kind === 'auto-fast'
    ? ['A100', 'G4', 'L4', ...(fits(gpuById('A100'), m) ? [] : ['A100-80'])].map(gpuById)
    : S.gpus.filter(g => g.id !== 'T4-HM').sort((a, b) => a.rate - b.rate);
  return pool.filter(g => g.eligible && fits(g, m));
}

/* ---- pieces used in more than one place ---- */
/* Moves the taxi instead of redrawing it, so it drives from stop to stop */
function road(el, stops, at) {
  if (!el.firstChild) el.innerHTML = TAXI + '<ol></ol>';
  el.style.setProperty('--at', at / (stops.length - 1));
  el.querySelector('ol').innerHTML = stops.map((s, i) => `<li class="${i === at ? 'now' : ''}" ${i === at ? 'aria-current="step"' : ''}>${s}</li>`).join('');
}
const copyBox = (value, label = '') => `<div class="copy"><code>${label ? `<small>${label}</small>` : ''}${esc(value)}</code><button class="btn small" data-copy="${esc(value)}">${t('copy')}</button></div>`;
const linkSteps = () => `<ol class="how"><li>${t('link1')}</li><li>${t('link2')}</li><li>${t('link3')}${copyBox(S.endpoint)}<span class="hint">${t('linkHint')}</span></li><li>${t('link4', { alias: esc(S.alias) })}</li><li>${t('link5')}</li></ol>`;
const justSeen = () => S.clientSeen != null && linkOpenedAt && Date.now() - S.clientSeen * 1000 >= linkOpenedAt - 1500;
const seenLine = () => `<p class="seen ${justSeen() || S.connected ? 'yes' : ''}" role="status">${t(justSeen() || S.connected ? 'seen' : 'waiting')}</p>`;

/* ---- first run ---- */
function setupStep() {
  const item = id => S.setup.items.find(i => i.id === id) || {};
  if (S.busy === 'project') return ['making', 1];
  if (S.busy === 'check') return ['check', 1];
  if (!item('login').ok) return [codeMode ? 'code' : login ? 'wait' : 'hello', 0, item('login').detail];
  if (!item('ssh').ok) return ['ssh', 1];
  if (!item('project').ok) return [terms ? 'terms' : 'proj', 1, item('project').detail];
  if (!item('balance').ok) return ['money', 1, item('balance').detail];
  return ['app', 2];
}
function drawSetup() {
  const [step, at, detail] = setupStep();
  const el = $('setup');
  if (!el.firstChild) el.innerHTML = '<div class="road"></div><div class="stage"></div>';
  draw('setupRoad', at, () => road(el.querySelector('.road'), [t('sLogin'), t('sColab'), t('sApp')], at));
  el.querySelector('.road').classList.toggle('run', ['check', 'making'].includes(step));
  if (step === 'app' && !linkOpenedAt) linkOpenedAt = Date.now();
  draw('setup', [step, detail, login, mine, step === 'app' && (justSeen() || S.connected)], () => {
    const b = (action, key, cls = '') => `<button class="btn ${cls}" data-do="${action}">${t(key)}</button>`;
    const page = (title, text, body = '') => `<h1>${t(title)}</h1><p class="lead">${t(text)}</p>${detail ? `<p class="note bad">${esc(detail)}</p>` : ''}${body}${detail ? `<div class="row"><button class="btn bare small" data-help>${t('askAgent')}</button></div>` : ''}`;
    const row = (...x) => `<div class="row">${x.join('')}</div>`;
    const plans = 'https://colab.research.google.com/signup';
    el.querySelector('.stage').innerHTML = {
      hello: () => page('helloTitle', 'helloText', row(detail ? b('check', 'again', 'go big') : '', b('login', 'signIn', detail ? '' : 'go big'), link(plans, 'plans', 'bare')) + `<p class="note">${t('helloNote')}</p>`),
      wait: () => page('waitTitle', 'waitText', row(b('login', 'reopen'), b('code', 'useCode', 'bare'))),
      code: () => page('signIn', 'codeText', row(link(login?.codeUrl, 'openCode')) + `<form class="code"><div class="row"><input id="code" autocomplete="off" spellcheck="false" aria-label="${t('codePh')}" placeholder="${t('codePh')}"><button class="btn go">${t('confirm')}</button></div></form>`),
      check: () => page('checkTitle', 'checkText'),
      making: () => page('makingTitle', 'makingText'),
      proj: () => page('projTitle', 'projText', mine
        ? `<form class="code" id="mineForm"><div class="row"><select id="mine" aria-label="${t('project')}">${mine.map(p => `<option>${esc(p)}</option>`).join('')}</select><button class="btn go">${t('useThis')}</button></div></form>`
        : row(b('project', detail ? 'retry' : 'makeProject', 'go big'), b('mine', 'useMine', 'bare'), b('logout', 'otherAccount', 'bare'))),
      terms: () => page('termsTitle', 'termsText', row(link('https://console.cloud.google.com/', 'openCloud', 'go big'), b('project', 'accepted'))),
      ssh: () => page('sshTitle', 'sshText', row(b('check', 'again', 'go big'))),
      money: () => page('moneyTitle', 'moneyText', row(link(plans, 'plans', 'go big'), b('check', 'again'), b('logout', 'otherAccount', 'bare'))),
      app: () => { const ok = justSeen() || S.connected; return page('appTitle', 'appText', linkSteps() + seenLine() + row(b('done', ok ? 'finish' : 'later', ok ? 'go big' : ''))); },
    }[step]();
  });
}
$('setup').onclick = async e => {
  const what = e.target.closest('[data-do]')?.dataset.do;
  if (!what) return;
  if (what === 'code') { codeMode = true; return render(); }
  if (what === 'mine') { const r = await act('setup/projects'); mine = r?.projects?.length ? r.projects : null; return render(); }
  e.target.disabled = true;
  const r = await act('setup/' + what);
  e.target.disabled = false;
  if (what === 'login' && r) login = { codeUrl: r.codeUrl };
  if (what === 'project') terms = !!r?.terms;
  if (what === 'logout') { login = null; codeMode = terms = false; mine = null; }
  render();
};
$('setup').onsubmit = e => {
  e.preventDefault();
  if (e.target.id === 'mineForm') act('setup/project', { project: $('mine').value });
  else act('setup/code', { code: $('code').value });
};

/* ---- meter ---- */
const write = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
function drawMeter() {
  const p = S.phase, on = isOn(), ready = p === 'ready';
  $('meter').hidden = !on;
  $('street').hidden = !['starting', 'ready'].includes(p);
  draw('balance', [S.balance, S.setup.ok], () => { $('balance').innerHTML = S.balance == null || !S.setup.ok ? '' : t('balance', { n: num(S.balance) }); });
  if (!on) return;
  const gpu = S.gpuHw?.name || gpuById(S.session?.gpu)?.name || '';
  const words = p === 'stopping' ? S.search ? 'cancel' : 'stopping' : p === 'error' ? 'errOn' : '';
  const ran = S.search ? live('wait', S.search.seconds) : S.session ? live('ride', S.session.seconds) : 0;
  $('headline').classList.toggle('words', !!words);
  write('headline', words ? t(words) : clock(ran));
  write('subline', words ? t(words + 'Sub') : S.search ? t('waitGpu') : ready ? `${(S.activeModel || '').replace(' (Colab Cloud)', '')}, ${gpu}` : gpu);
  const figs = S.session && !words ? [[t('spent'), num(ran / 3600 * S.session.rate)], [t('rate'), num(S.session.rate)]] : [];
  if (ready && S.idleLeft != null) figs.push([t('idleLeft'), clock(live('idle', S.idleLeft, S.answering ? 0 : -1)).slice(3)]);
  draw('figs', figs, () => { $('figures').innerHTML = figs.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join(''); });
  write('stop', t(S.search ? 'cancelSearch' : 'stop'));
  $('stop').disabled = p === 'stopping';
  $('ride').classList.toggle('run', p === 'starting' || S.answering);
  const at = ready ? 3 : Math.max(0, ['gpu', 'download', 'load'].indexOf(S.step === 'taken' ? 'load' : S.step));
  draw('ride', [at, ready], () => ready ? road($('ride'), ['Google Colab', t('here')], 1) : road($('ride'), [t('stGpu'), t('stDownload'), t('stLoad'), t('stReady')], at));
}

function drawAlert() {
  const bad = clientError || S.error, text = bad || S.notice;
  const again = clientError ? null : S.again, m = model();
  const t4 = again === 'busy' && sel.gpu !== 'T4-HM' && gpuById('T4-HM').eligible && m.vram_gb <= 45;
  draw('alert', [bad, text, again, t4], () => {
    $('alert').hidden = !text;
    $('alert').className = 'alert' + (bad ? ' error' : '');
    $('alert').innerHTML = text ? `<pre>${esc(text)}</pre>${again ? `<button class="btn small" data-again="${again === 'stop' ? 'stop' : 'start'}">${t('retry')}</button>` : ''}${t4 ? `<button class="btn small" data-again="t4">${t('tryT4')}</button>` : ''}${bad ? `<button class="btn small" data-help>${t('askAgent')}</button>` : ''}<button class="btn small" data-dismiss>${t('dismiss')}</button>` : '';
  });
}

/* ---- desk ---- */
function drawDesk() {
  const m = model(), on = isOn(), lit = S.session?.gpu;
  $('idleHead').hidden = on;
  $('rides').hidden = on;
  $('gauge').hidden = $('arrived').hidden = $('facts').hidden = !on;
  $('desk').classList.toggle('on', on);
  drawLog();
  const swap = !!S.session && ['ready', 'error'].includes(S.phase) && (sel.model_id !== S.activeModelId || sel.ctx !== S.selection.ctx);
  const target = lit || (sel.gpu.startsWith('auto') ? null : sel.gpu), g = target && gpuById(target);
  const spill = g?.id === 'T4-HM' && !fits(g, m) && m.vram_gb <= 45, bad = g && !fits(g, m) && !spill;
  draw('route', [S.account, m, swap, S.connected, S.phase, bad], () => {
    const busy = ['starting', 'stopping'].includes(S.phase);
    $('route').innerHTML = `<li><div><b>Google Colab</b><p class="soft">${esc(S.account)}</p></div></li>
      <li><div><b>${esc(m.name)}</b><p class="soft">${gb(m.vram_gb)} GB${m.quant ? ', ' + esc(m.quant) : ''}</p></div><span class="row">${swap ? `<button class="btn go" id="swap" ${bad ? 'disabled' : ''}>${t('loadThis')}</button>` : ''}<button class="btn" id="openModels" ${busy ? 'disabled' : ''}>${t('change')}</button></span></li>
      <li><div><b>Unsloth</b><p class="soft">${t(S.connected ? 'linked' : 'notLinked')}</p></div><button class="btn" data-link>${t(S.connected ? 'guide' : 'connect')}</button></li>`;
  });
  if (on) { drawGauge(); drawFacts(); return drawArrived(); }

  // Big models start from the same GPU either way: then one automatic choice is enough
  const autos = Object.fromEntries(['auto-fast', 'auto-cheap'].map(k => [k, autoOrder(k)]));
  const same = autos['auto-fast'][0]?.id === autos['auto-cheap'][0]?.id;
  if (same) delete autos['auto-fast'];
  const chosen = same && sel.gpu === 'auto-fast' ? 'auto-cheap' : sel.gpu;
  if (!sel.gpu.startsWith('auto')) showAll = true;
  draw('rack', [S.gpus, sel, m, showAll, Math.floor(S.balance || 0)], () => {
    const hours = rate => S.balance ? `<small>${t('hours', { n: Math.floor(S.balance / rate) })}</small>` : '';
    const ride = (id, cls, name, sub, cost, off) => `<button class="ride ${cls}" role="radio" aria-checked="${chosen === id}" data-gpu="${id}" ${off ? 'disabled' : ''}><span><b>${name}</b><span>${sub}</span></span><span class="cost">${cost}</span></button>`;
    $('rack').innerHTML = Object.entries(autos).map(([id, o]) => ride(id, '', t(same ? 'auto' : id === 'auto-fast' ? 'fast' : 'cheap'),
      o.length ? o.map(x => esc(x.name)).join(t('then')) : t('none'), o.length ? t('perHour', { n: num(o[0].rate) }) + hours(o[0].rate) : '', !o.length)).join('')
      + `<button class="btn bare small more" id="more" aria-expanded="${showAll}">${t('exact')}<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 8 5 5 5-5"/></svg></button>`
      + (showAll ? S.gpus.map(x => ride(x.id, 'one', esc(x.name), `${x.vram} GB, ${t('tip_' + x.id)}`,
        x.eligible ? t(x.exact ? 'perHour' : 'perHourAbout', { n: num(x.rate) }) : `<small>${t('notEnabled')}</small>`, !x.eligible)).join('') : '')
      + (bad ? `<p class="fit bad">${t('noFit', { model: esc(m.name), w: gb(m.vram_gb), gpu: esc(g.name), v: g.vram })}</p>` : spill ? `<p class="fit soft">${t('spill')}</p>` : '');
  });
  const order = g ? [g] : autos[chosen], max = Math.max(...order.map(x => x.rate)), min = Math.min(...order.map(x => x.rate));
  $('start').textContent = t('start');
  $('start').disabled = !order.length || !!bad || (g && !g.eligible);
  $('startNote').textContent = !order.length ? '' : max > min ? t('noteAuto', { n: num(min), m: num(max) }) : t('noteOne', { n: num(min) });
}
/* Speed of each answer: grey the earlier ones, yellow the latest */
function drawGauge() {
  const p = S.phase, r = S.ride, ready = p === 'ready';
  const find = S.search, left = find?.resume != null ? Math.ceil(live('resume', find.resume, -1)) : null;
  draw('gauge', [p, S.step, r.live, r.answers, S.answering, find?.gpus, find?.round, left], () => {
    if (find) {
      const off = p === 'stopping';
      $('gauge').innerHTML = `<h2>${t(off ? 'now_cancel' : 'now_gpu')}</h2><p class="lead">${off ? t('why_cancel') : left != null ? t('why_pause', { n: left }) : t(find.round > 1 ? 'why_again' : 'why_gpu')}</p>`
        + (off ? '' : `<ul class="asked">${find.gpus.map(g => `<li class="${g.state}"><b>${esc(g.name)}</b><span>${t('ask_' + g.state)}</span></li>`).join('')}</ul>`);
      return;
    }
    if (!ready) {
      const key = p === 'starting' ? S.step || 'gpu' : p === 'idle' ? 'load' : p;
      $('gauge').innerHTML = `<h2>${t('now_' + key)}</h2><p class="lead">${t('why_' + key)}</p>`;
      return;
    }
    const top = Math.max(1, ...r.answers.map(a => a.speed)), last = r.answers.at(-1), shown = r.live ?? last?.speed;
    const tip = a => esc(t('tip', { n: num(a.speed, 0), w: a.tokens.toLocaleString(lang) }));
    $('gauge').innerHTML = `<h2>${t(S.answering ? 'writing' : 'speed')}</h2>
      <p class="big"><b>${shown == null ? '0' : num(shown, 0)}</b> ${t('perSecond')}</p>`
      + (r.answers.length ? `<div class="bars" role="img" aria-label="${t('barsLabel', { n: r.answers.length, m: num(top, 0) })}">${r.answers.map(a => `<i data-tip="${tip(a)}"><u style="height:${Math.max(3, a.speed / top * 100)}%"></u></i>`).join('')}</div><p class="soft">${t('barsNote')}</p>`
        : `<p class="soft">${t(S.answering ? 'reading' : 'noSpeed')}</p>`);
  });
}
function drawFacts() {
  const r = S.ride, hw = S.gpuHw, whole = n => Number(n).toLocaleString(lang);
  const facts = [['answers', whole(S.requests)], ['written', whole(r.written)], ['read', whole(r.read)],
    ['average', r.average == null ? '' : num(r.average, 0)], ['memory', hw ? t('of', { n: gb(hw.used_mb / 1024), m: gb(hw.total_mb / 1024) }) : ''],
    ['left', S.balance != null && S.session?.rate ? t('leftHours', { n: Math.floor(S.balance / S.session.rate) }) : '']];
  draw('facts', facts, () => { $('facts').innerHTML = facts.map(([k, v]) => `<div><dt>${t(k)}</dt><dd>${v || '–'}</dd></div>`).join(''); });
}
function drawLog() {
  draw('logs', S.logs, () => {
    const el = $('logs'), end = el.scrollHeight - el.scrollTop - el.clientHeight < 30;
    el.textContent = S.logs.join('\n') || t('noLogs');
    if (end) el.scrollTop = el.scrollHeight;
  });
}
function drawArrived() {
  const ready = S.phase === 'ready';
  draw('arrived', [ready, S.client, S.endpoint, S.alias], () => {
    $('arrived').innerHTML = `<h2>${t('useTitle')}</h2>${ready ? '' : `<p class="soft" style="margin-bottom:16px">${t('useWait')}</p>`}
      <ol class="how"><li>${t('use1')}</li><li>${t('use2', { alias: esc(S.alias) })}</li></ol>
      <div class="row">${S.client?.desktop ? `<button class="btn ${ready ? 'go' : ''}" id="openClient">${t('openClient')}</button>` : S.client?.up ? link(S.client.url, 'openClient', ready ? 'go' : '') : ''}${ready ? link(S.chatUrl, 'openChat') : ''}</div>`;
  });
}

/* ---- model sheet ---- */
const hf = { repos: null, open: '', versions: null, busy: false, error: '' };
let hfTimer = 0, hfTurn = 0;
const folder = { open: false, message: '', bad: false };
const item = (m, title, sub) => `<button class="item" role="radio" aria-checked="${m.id === sel.model_id}" data-model="${esc(m.id)}"><b>${esc(title)}</b><span class="gb">${gb(m.vram_gb)} GB</span>${sub ? `<small>${sub}</small>` : ''}</button>`;

function drawModels() {
  for (const b of $('modelTabs').children) b.setAttribute('aria-pressed', b.dataset.group === group);
  $('hfQuery').hidden = group !== 'search';
  draw('models', [group, sel.model_id, S.activeModelId, group === 'search' ? hf : S.models, S.folders, folder], () => {
    const list = $('modelList'), top = list.scrollTop;
    if (group === 'search') {
      const versions = () => hf.versions == null ? `<p class="empty">${esc(hf.error || t('hfSearching'))}</p>`
        : hf.versions.length ? `<div class="versions">${hf.versions.map(v => item(v, v.quant || v.name)).join('')}</div>` : `<p class="empty">${t('hfEmpty')}</p>`;
      list.innerHTML = hf.repos == null ? `<p class="empty">${esc(hf.error || t(hf.busy ? 'hfSearching' : 'hfHint'))}</p>`
        : !hf.repos.length ? `<p class="empty">${t('hfNone')}</p>`
        : hf.repos.map(r => `<button class="item" data-repo="${esc(r.repo)}" aria-expanded="${r.repo === hf.open}"><b>${esc(r.repo)}</b><small>${t('hfDownloads', { n: Number(r.downloads).toLocaleString(lang, { notation: 'compact' }) })}</small></button>${r.repo === hf.open ? versions() : ''}`).join('');
    } else {
      const some = S.models.filter(m => m.group === group).sort((a, b) => a.vram_gb - b.vram_gb);
      list.innerHTML = some.length ? some.map(m => item(m, m.name, [m.id === S.activeModelId ? t('running') : '', esc(m.quant || ''), esc(m.repo.split('/')[0])].filter(Boolean).join(', '))).join('') : `<p class="empty">${t('noModels')}</p>`;
      if (group === 'library') list.innerHTML += `<div class="folders"><p>${t('foldersNote')}</p>
        <button class="btn small" id="showFolders" aria-expanded="${folder.open}">${t('folders', { n: S.folders.length })}</button>
        ${folder.open ? `<ul>${S.folders.map(f => `<li><span>${esc(f.path)}</span>${f.own ? `<button class="btn small" data-unfolder="${esc(f.path)}">${t('remove')}</button>` : ''}</li>`).join('')}</ul>
        <form id="folderForm"><input id="folderPath" spellcheck="false" autocomplete="off" aria-label="${t('folderPh')}" placeholder="${t('folderPh')}"><button class="btn">${t('add')}</button></form>` : ''}
        <p role="status" class="${folder.bad ? 'bad' : ''}">${esc(folder.message)}</p></div>`;
    }
    list.scrollTop = top;
  });
}
async function searchHf(query) {
  const turn = ++hfTurn;
  Object.assign(hf, { repos: null, open: '', versions: null, error: '', busy: !!query });
  drawModels();
  if (!query) return;
  try {
    const { repos } = await post('hf/search', { query });
    if (turn === hfTurn) hf.repos = repos;
  } catch (e) { if (turn === hfTurn) hf.error = e.message; }
  if (turn === hfTurn) { hf.busy = false; drawModels(); }
}
async function openRepo(repo) {
  if (hf.open === repo) { hf.open = ''; return drawModels(); }
  Object.assign(hf, { open: repo, versions: null, error: '' });
  drawModels();
  try {
    const { versions } = await post('hf/versions', { repo });
    if (hf.open === repo) hf.versions = versions;
  } catch (e) { if (hf.open === repo) hf.error = e.message; }
  poll();
}
async function scanFolders(body = {}) {
  try {
    const { found } = await post('models', body);
    folder.bad = false;
    folder.message = body.add ? found > 0 ? t('folderFound', { n: found }) : t('folderNone') : '';
  } catch (e) { folder.bad = true; folder.message = e.message; }
  await poll();
}
function openModels() {
  folder.message = '';
  scanFolders();
  group = S.models.find(m => m.id === sel.model_id)?.group || 'preset';
  drawModels();
  $('modelSheet').showModal();
  $('modelList').querySelector('[aria-checked="true"]')?.scrollIntoView({ block: 'center' });
}
$('modelTabs').onclick = e => { if (e.target.dataset.group) { group = e.target.dataset.group; drawModels(); if (group === 'search') $('hfQuery').focus(); } };
$('hfQuery').oninput = e => { clearTimeout(hfTimer); hfTimer = setTimeout(() => searchHf(e.target.value.trim()), 400); };
$('modelList').onclick = async e => {
  if (e.target.id === 'showFolders') { folder.open = !folder.open; drawModels(); return $('showFolders').focus(); }
  if (e.target.dataset.unfolder) return scanFolders({ remove: e.target.dataset.unfolder });
  const r = e.target.closest('[data-repo]'), b = e.target.closest('[data-model]');
  if (r) return openRepo(r.dataset.repo);
  if (!b) return;
  const id = b.dataset.model;
  if (!S.models.some(m => m.id === id)) await poll();
  sel.model_id = id;
  $('modelSheet').close();
  render();
};

$('modelList').onsubmit = e => { e.preventDefault(); if ($('folderPath').value.trim()) scanFolders({ add: $('folderPath').value }); };

/* ---- connect sheet ---- */
function drawLink() {
  for (const b of $('linkTabs').children) b.setAttribute('aria-pressed', b.dataset.way === way);
  draw('link', [way, S.endpoint, S.alias, justSeen(), S.connected], () => {
    $('linkBody').innerHTML = {
      unsloth: () => linkSteps() + seenLine(),
      other: () => `<p>${t('otherIntro')}</p>${copyBox(S.endpoint, t('baseUrl'))}${copyBox(S.alias, t('modelId'))}<p class="soft" style="margin-top:14px">${t('apiKey')}</p>`,
      agent: () => `<p>${t('agentIntro')}</p><button class="btn go" style="margin-top:14px" data-label="copyPrompt" data-copy="${esc(PROMPTS[lang](S))}">${t('copyPrompt')}</button><pre class="prompt">${esc(PROMPTS[lang](S))}</pre>`,
    }[way]();
  });
}
$('linkTabs').onclick = e => { if (e.target.dataset.way) { way = e.target.dataset.way; drawLink(); } };

/* ---- links to the project, and help from an agent ---- */
function drawProject() {
  draw('project', [S.github, S.coffee], () => {
    const g = S.github, stars = g.stars == null ? '' : g.stars.toLocaleString(lang, { notation: 'compact', maximumFractionDigits: 1 });
    $('stars').hidden = $('coffee').hidden = false;
    $('stars').href = g.url;
    $('stars').querySelector('span').textContent = stars;
    $('stars').title = t('starTitle');
    $('stars').setAttribute('aria-label', stars ? t('starCount', { n: stars }) : t('starTitle'));
    $('coffee').href = S.coffee;
    $('coffee').title = t('coffee');
    $('coffee').setAttribute('aria-label', t('coffee'));
    $('newer').hidden = !g.newer;
    $('newer').href = g.url + '/releases';
    $('newer').textContent = t('newer', { v: g.newer });
  });
  $('report').href = `${S.github.issues}?${new URLSearchParams({ body: t('issue', { v: S.version, os: S.os }) })}`;
}
/* People paste logs in public places: the account, the project and the name of the user folder stay out */
const hidePrivate = text => [[S.account, '[…]'], [S.project, '[…]'], [S.userHome, '~'], [S.userHome.replaceAll('\\', '/'), '~'], [S.userHome.replaceAll('\\', '\\\\'), '~']]
  .filter(([secret]) => secret).reduce((out, [secret, shown]) => out.replaceAll(secret, shown), text);

/* Everything an agent needs to start, without the account and the project name */
function helpText() {
  const bad = clientError || S.error || S.setup.items.find(i => !i.ok && i.detail)?.detail || S.notice || '';
  return HELP[lang]({ ...S, home: hidePrivate(S.home) }, hidePrivate(bad), hidePrivate(S.logs.slice(-40).join('\n')));
}

/* Browser notifications, while this window is open: the wait can last minutes, so people do something else meanwhile */
const wantsNews = () => localStorage.getItem('notify') === '1' && 'Notification' in window && Notification.permission === 'granted';
function tellNews() {
  const p = S.phase, was = phaseBefore;
  phaseBefore = p;
  if (!was || was === p || !document.hidden || !wantsNews()) return;
  const text = p === 'ready' ? t('newsReady', { m: (S.activeModel || '').replace(' (Colab Cloud)', '') }) : p === 'error' ? S.error : p === 'idle' ? S.notice : '';
  if (text) new Notification('GPU Taxi Cloud', { body: text, icon: '/icon.ico', tag: 'ride' });
}
$('notify').onchange = async e => {
  let on = e.target.checked;
  if (on && 'Notification' in window && Notification.permission !== 'granted') on = await Notification.requestPermission() === 'granted';
  localStorage.setItem('notify', on ? '1' : '0');
  $('menuMsg').textContent = e.target.checked && !on ? t('notifyNo') : '';
  e.target.checked = on;
};

/* ---- settings sheet ---- */
function drawMenu() {
  for (const b of $('menuTabs').children) b.setAttribute('aria-pressed', b.dataset.tab === tab);
  $('general').hidden = tab !== 'general'; $('history').hidden = tab !== 'history';
  draw('info', [S.account, S.project, S.endpoint, S.version], () => {
    $('info').innerHTML = [['account', S.account], ['project', S.project], ['address', S.endpoint], ['version', S.version]].filter(x => x[1]).map(([k, v]) => `<dt>${t(k)}</dt><dd>${esc(v)}</dd>`).join('');
    $('logout').hidden = !S.account;
  });
  draw('history', S.history, () => {
    $('history').innerHTML = S.history.length ? S.history.map(h => `<div class="past"><b>${esc(h.model)}</b><span>${h.spent == null ? '' : t('units', { n: num(h.spent) })}</span><small>${esc(h.endedAt)}, ${esc(h.gpu)}, ${t(h.reason === 'idle' ? 'idleReason' : h.reason)}</small><small>${clock(h.seconds)}</small>${h.tokens ? `<small>${t('pastTokens', { n: h.tokens.toLocaleString(lang) })}</small><small>${t('pastSpeed', { n: num(h.speed, 0) })}</small>` : ''}</div>`).join('') : `<p class="soft">${t('noHistory')}</p>`;
  });
}
$('menuTabs').onclick = e => { if (e.target.dataset.tab) { tab = e.target.dataset.tab; drawMenu(); } };
$('openMenu').onclick = () => { if (S) { tab = 'general'; $('menuMsg').textContent = ''; $('github').checked = S.github.on; $('notify').checked = wantsNews(); drawMenu(); $('menuSheet').showModal(); } };
$('spendMax').onchange = e => act('settings', { spend_max: Number(e.target.value) });
$('github').onchange = e => act('settings', { github: e.target.checked });
$('language').onchange = e => act('settings', { language: e.target.value });
$('copyLogs').dataset.label = 'copyLogs';
$('copyLogs').onclick = e => copy(e.target, hidePrivate(S.logs.join('\n')));
$('logout').onclick = async () => {
  try { await post('setup/logout'); login = null; codeMode = terms = false; mine = null; linkOpenedAt = 0; $('menuSheet').close(); } catch (e) { $('menuMsg').textContent = e.message; }
  poll();
};
$('quit').onclick = async () => {
  try { await post('quit'); $('menuSheet').close(); setTimeout(poll, 600); window.close(); /* a browser tab may refuse: then the page says that the app is closed */ } catch (e) { $('menuMsg').textContent = e.message; }
};

/* ---- page ---- */
function drawStatic() {
  draw('static', 0, () => {
    document.documentElement.lang = lang;
    for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t);
    for (const el of document.querySelectorAll('[data-close]')) el.setAttribute('aria-label', t('close'));
    $('openMenu').setAttribute('aria-label', t('settings'));
    $('openMenu').title = t('settings');
    $('hfQuery').placeholder = t('hfPlaceholder');
    $('hfQuery').setAttribute('aria-label', t('hfPlaceholder'));
    $('ctx').innerHTML = [8192, 16384, 32768, 65536, 131072].map(n => `<option value="${n}">${t('ctx' + n)}</option>`).join('');
    $('idle').innerHTML = [15, 30, 60, 90, 0].map(n => `<option value="${n}">${n ? t('minutes', { n }) : t('never')}</option>`).join('');
    $('spendMax').innerHTML = [0, 5, 10, 25, 50, 100].map(n => `<option value="${n}">${n ? t('spendUpTo', { n }) : t('spendNever')}</option>`).join('');
    $('spendMax').value = S.spendMax;
    $('ctx').value = sel.ctx; $('idle').value = S.idleMin; $('language').value = lang;
  });
}
function message(title, text) {
  $('setup').hidden = false; $('desk').hidden = $('meter').hidden = $('street').hidden = true;
  $('setup').innerHTML = `<div class="stage"><h1>${t(title)}</h1><p class="lead">${t(text)}</p></div>`;
  for (const k in drawn) delete drawn[k];
}
function render() {
  drawStatic(); drawMeter(); drawAlert(); drawProject(); tellNews();
  if (!S.setup.checked) return message('loading', 'loadingSub');
  if ($('setup').querySelector('.stage') && !$('setup').querySelector('.road')) $('setup').innerHTML = '';
  /* An expired sign-in hides nothing: the GPU can be turned off only after signing in again */
  const signedOut = S.phase === 'idle' && S.setup.items.some(i => i.id === 'login' && !i.ok);
  const setup = (!isOn() || signedOut) && (!S.setup.ok || !S.onboarded);
  $('setup').hidden = !setup;
  $('desk').hidden = setup;
  if (setup) drawSetup(); else { linkOpenedAt = $('linkSheet').open ? linkOpenedAt : 0; drawDesk(); }
  if ($('modelSheet').open) drawModels();
  if ($('linkSheet').open) drawLink();
  if ($('menuSheet').open) drawMenu();
}
async function poll() {
  try {
    S = await (await fetch('/api/status')).json();
    offline = false;
  } catch {
    offline = true;
    $('alert').hidden = true;
    return message('offline', S?.session ? 'offlineOn' : 'offlineSub');
  }
  S.at = performance.now() / 1000;
  lang = S.lang;
  if (!sel) sel = { ...S.selection };
  render();
}

$('start').onclick = () => { scrollTo(0, 0); act('start', { ...sel, gpu: $('rack').querySelector('[aria-checked="true"]').dataset.gpu }); };
$('stop').onclick = () => act('stop');
$('rack').onclick = e => {
  if (e.target.closest('#more')) {
    showAll = !showAll;
    if (!showAll && !sel.gpu.startsWith('auto')) sel.gpu = 'auto-fast';
    render();
    return $('more').focus();
  }
  const b = e.target.closest('[data-gpu]');
  if (!b) return;
  sel.gpu = b.dataset.gpu;
  render();
  $('rack').querySelector('[aria-checked="true"]')?.focus();
};
$('route').onclick = e => {
  if (e.target.id === 'openModels') openModels();
  if (e.target.id === 'swap') act('start', { ...sel, gpu: S.selection.gpu });
};
$('ctx').onchange = e => { sel.ctx = Number(e.target.value); render(); };
$('idle').onchange = e => act('settings', { idle_min: Number(e.target.value) });
document.addEventListener('click', e => {
  const c = e.target.closest('[data-copy]');
  if (c) copy(c, c.dataset.copy);
  const h = e.target.closest('[data-help]');
  if (h) { h.dataset.label = 'askAgent'; copy(h, helpText()); }
  if (e.target.closest('[data-link]')) { linkOpenedAt = Date.now(); drawLink(); $('linkSheet').showModal(); }
  if (e.target.closest('[data-close]') || e.target.matches('dialog')) e.target.closest('dialog').close();
  if (e.target.closest('[data-dismiss]')) act('dismiss');
  if (e.target.id === 'openClient') act('open_client');
  const again = e.target.closest('[data-again]')?.dataset.again;
  if (again === 'stop') act('stop');
  else if (again) act('start', again === 't4' ? { ...sel, gpu: 'T4-HM' } : sel);
});

/* With no automatic shutdown at all, closing the window would leave the GPU on with nobody watching */
addEventListener('beforeunload', e => { if (S?.session && !S.idleMin && !S.spendMax) e.preventDefault(); });

/* Faster while an answer is being written, so the speed feels live */
async function loop() { try { await poll(); } finally { setTimeout(loop, S?.answering ? 700 : 2000); } }
setInterval(() => { if (!offline && S?.setup.checked && isOn()) { drawMeter(); if (S.search) drawGauge(); } }, 200);
loop();
