{
'use strict';

/* ---------- helpers: every piece of data goes in as text, never as markup ---------- */
const $ = (s, r = document) => r.querySelector(s);
const SVGNS = 'http://www.w3.org/2000/svg';
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'css') for (const [p, val] of Object.entries(v)) el.style.setProperty(p, val);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  return el;
}
function svgEl(tag, attrs) { const el = document.createElementNS(SVGNS, tag); for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v); return el; }
const clock = t => { t = Math.max(0, Math.floor(t || 0)); const hh = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = String(t % 60).padStart(2, '0'); return hh ? `${hh}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`; };
const size = b => b > 1 << 30 ? (b / (1 << 30)).toFixed(1) + ' جيجا' : (b / (1 << 20)).toFixed(1) + ' ميجا';
async function api(path, opt) {
  const r = await fetch(path, opt);
  if (!r.ok) { let m = 'حدث خطأ'; try { m = (await r.json()).detail || m; } catch {} throw new Error(m); }
  return r.json();
}
let toastT;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 3600); }
const store = { get(k, d) { try { return JSON.parse(localStorage.getItem('mt.' + k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem('mt.' + k, JSON.stringify(v)); } catch {} } };

const EMO = {
  neutral: ['هادئ', '#8d99a6'], happy: ['مرتاح', '#e0a800'], sad: ['حزين', '#3d6fd9'], angry: ['معصّب', '#d63a3a'],
  fearful: ['قلق', '#8e44ad'], surprised: ['متفاجئ', '#13a89e'], disgusted: ['منزعج', '#6b8e23'],
  other: ['أخرى', '#c4c4c4'], unknown: ['غير واضح', '#4a5553'],
};
const STAGES = [['decode', 'قراءة الملف'], ['lid', 'تحديد اللغة'], ['asr', 'تحويل الكلام لنص'], ['speakers', 'تمييز المتحدثين'], ['normalize', 'تصحيح الصياغة'], ['translate', 'الترجمة'], ['emotion', 'تحليل النبرة'], ['report', 'التقرير العام']];
const SPK = ['#0e7a6e', '#c2571a', '#4b5bd6', '#b0306f', '#2f7d32', '#8a6400', '#00838f', '#6a4c93'];
const spkColor = n => SPK[(n - 1) % SPK.length];
const spkChip = n => n ? h('span', { class: 'spk', text: 'متحدث ' + n, css: { '--sc': spkColor(n) } }) : null;
const KIND = { edu: 'درس تعليمي', comedy: 'سكتش كوميدي', drama: 'مسلسل أو فيلم', general: 'مقطع عام' };
const ICON = {
  video: 'M4 6h11v12H4zM15 10l5-3v10l-5-3',
  audio: 'M9 18V6l10-2v12M9 18a3 3 0 1 1-3-3 3 3 0 0 1 3 3zM19 16a3 3 0 1 1-3-3 3 3 0 0 1 3 3z',
};
const icon = kind => { const s = svgEl('svg', { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.8', 'stroke-linejoin': 'round' }); s.append(svgEl('path', { d: ICON[kind] })); return s; };

/* ---------- state ---------- */
let info = null, jobs = [], picked = [], current = null, result = null, media = null, pollT = null;

/* ---------- header pills & options ---------- */
async function loadInfo() {
  try { info = await api('/api/info'); } catch { return; }
  const p = $('#pills'); p.replaceChildren(
    h('span', { class: 'pill ok', text: 'أوفلاين بالكامل' }),
    h('span', { class: 'pill' + (info.gpu ? ' ok' : ''), text: info.gpu ? 'كرت الشاشة: ' + info.gpu : 'يعمل على المعالج' }),
    h('span', { class: 'pill' + (info.llm ? ' ok' : ''), text: info.llm ? 'الشرح والتقرير جاهز' : 'الشرح والتقرير متوقف' }),
    ...(info.mms_count ? [h('span', { class: 'pill ok', text: `${info.african_mms} لغة أفريقية مثبتة` })] : []),
  );
  const src = $('#source');
  info.sources.sort((a, b) => a.name.localeCompare(b.name, 'ar'));
  src.append(...info.sources.map(l => h('option', { value: l.code, text: l.name === l.code ? l.code : `${l.name} (${l.code})` })));
  $('#target').replaceChildren(...info.targets.map(l => h('option', { value: l.code, text: l.name })));
  src.value = store.get('source', 'auto'); if (!src.value) src.value = 'auto';
  $('#target').value = store.get('target', 'arb_Arab'); if (!$('#target').value) $('#target').value = 'arb_Arab';
  const okQ = info.qualities || ['best', 'balanced', 'fast'];
  for (const b of $('#quality').children) {
    const ok = okQ.includes(b.dataset.v);
    b.disabled = !ok; b.title = ok ? '' : 'نموذج هذي الجودة غير مثبت على هذا الجهاز';
  }
  let q = store.get('quality', info.default_quality || 'best');
  if (!okQ.includes(q)) q = okQ.includes(info.default_quality) ? info.default_quality : okQ[0];
  setQuality(q);
  $('#optEmotion').checked = store.get('emotion', true);
  $('#optReport').checked = store.get('report', true);
  $('#optSpeakers').checked = store.get('speakers', true);
  $('#optNormalize').checked = store.get('normalize', true);
  const k = document.querySelector(`#kinds input[value="${store.get('kind', 'edu')}"]`); if (k) k.checked = true;
}
$('#kinds').addEventListener('change', e => store.set('kind', e.target.value));
function setQuality(v) { for (const b of $('#quality').children) b.setAttribute('aria-checked', String(b.dataset.v === v)); }
$('#quality').addEventListener('click', e => { const b = e.target.closest('button'); if (b && !b.disabled) { setQuality(b.dataset.v); store.set('quality', b.dataset.v); } });
$('#quality').addEventListener('keydown', e => {
  if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  const bs = [...$('#quality').children].filter(b => !b.disabled), i = bs.findIndex(b => b.getAttribute('aria-checked') === 'true');
  const n = bs[(i + (e.key === 'ArrowLeft' ? 1 : bs.length - 1)) % bs.length]; setQuality(n.dataset.v); n.focus(); store.set('quality', n.dataset.v);
});
for (const [id, key] of [['#source', 'source'], ['#target', 'target']]) $(id).addEventListener('change', e => store.set(key, e.target.value));
for (const [id, key] of [['#optEmotion', 'emotion'], ['#optReport', 'report'], ['#optSpeakers', 'speakers'], ['#optNormalize', 'normalize']]) $(id).addEventListener('change', e => store.set(key, e.target.checked));

/* ---------- drop zone waveform ---------- */
(function wave() {
  const s = $('#waveSvg'), n = 64;
  for (let i = 0; i < n; i++) {
    const v = 0.25 + 0.75 * Math.abs(Math.sin(i * 0.37) * Math.cos(i * 0.11 + 1));
    const r = svgEl('rect', { x: i * (600 / n) + 2, y: 120 - v * 110, width: 600 / n - 4, height: v * 110, rx: 2 });
    if (i % 9 === 4) r.classList.add('hot');
    r.style.animationDelay = (i * 0.045) + 's';
    s.append(r);
  }
})();

/* ---------- picking files ---------- */
const drop = $('#drop');
['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', e => addFiles(e.dataTransfer.files));
$('#fileInput').addEventListener('change', e => { addFiles(e.target.files); e.target.value = ''; });
function addFiles(list) {
  for (const f of list) {
    if (!/^(video|audio)\//.test(f.type) && !/\.(mkv|opus|amr|m4a|wma|flac|oga|3gp)$/i.test(f.name)) { toast(`الملف "${f.name}" ليس مقطعاً أو صوتاً`); continue; }
    if (info && info.max_mb && f.size > info.max_mb * 1048576) { toast(`الملف "${f.name}" أكبر من الحد المضبوط`); continue; }
    if (store.get(fileKey(f), null)) toast(`"${f.name}" مرفوع جزئياً من قبل، بيكمل من مكان ما وقف`);
    picked.push(f);
  }
  renderPicked();
}
function renderPicked() {
  $('#picked').replaceChildren(...picked.map((f, i) => h('li', {}, icon(f.type.startsWith('audio') ? 'audio' : 'video'), h('span', { text: f.name }), h('small', { class: 'hint', text: size(f.size) }),
    h('button', { type: 'button', 'aria-label': 'إزالة ' + f.name, text: '×', onclick: () => { picked.splice(i, 1); renderPicked(); } }))));
  $('#startBtn').disabled = !picked.length;
  $('#startHint').textContent = picked.length ? `${picked.length} ملف جاهز` : '';
}

/* ---------- upload: chunked + resumable, any size ---------- */
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fileKey = f => `up.${f.name}.${f.size}.${f.lastModified}`;
function eta(sec) { if (!isFinite(sec) || sec <= 0) return ''; return sec > 3600 ? `${Math.floor(sec / 3600)} س ${Math.round(sec % 3600 / 60)} د` : sec > 60 ? `${Math.round(sec / 60)} د` : `${Math.round(sec)} ث`; }
async function uploadOne(f, opts, onProg) {
  let uid = store.get(fileKey(f), null), received = 0, chunk = 16 * 1048576;
  if (uid) { try { received = (await api('/api/uploads/' + uid)).received; } catch { uid = null; } }
  if (!uid) {
    const r = await api('/api/uploads', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: f.name, size: f.size }) });
    uid = r.upload; chunk = r.chunk; received = 0; store.set(fileKey(f), uid);
  }
  const t0 = performance.now(), start = received;
  while (received < f.size) {
    const part = f.slice(received, Math.min(received + chunk, f.size));
    let ok = false;
    for (let attempt = 0; attempt < 6 && !ok; attempt++) {
      try {
        const r = await fetch(`/api/uploads/${uid}?offset=${received}`, { method: 'PUT', body: part, headers: { 'Content-Type': 'application/octet-stream' } });
        if (r.status === 409) { received = (await r.json()).received; ok = true; break; }
        if (!r.ok) { let m = 'تعذّر الرفع'; try { m = (await r.json()).detail || m; } catch {} throw Object.assign(new Error(m), { fatal: r.status < 500 }); }
        received = (await r.json()).received; ok = true;
      } catch (e) {
        if (e.fatal) throw e;
        onProg(received, 'انقطع الاتصال، إعادة المحاولة…');
        await sleep(Math.min(30000, 1000 * 2 ** attempt));
      }
    }
    if (!ok) throw new Error('انقطع الاتصال. اختر نفس الملف مرة ثانية ويكمل الرفع من مكان ما وقف.');
    const secs = (performance.now() - t0) / 1000, speed = (received - start) / Math.max(secs, 0.001);
    onProg(received, `${size(speed)}/ث · باقي ${eta((f.size - received) / speed)}`);
  }
  const job = await api(`/api/uploads/${uid}/finish`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(opts) });
  store.set(fileKey(f), null);
  return job;
}
$('#startBtn').addEventListener('click', async () => {
  const opts = {
    source: $('#source').value, target: $('#target').value, emotion: $('#optEmotion').checked, report: $('#optReport').checked,
    quality: $('#quality [aria-checked=true]').dataset.v, kind: $('#kinds input:checked').value, speakers: $('#optSpeakers').checked, normalize: $('#optNormalize').checked,
  };
  const btn = $('#startBtn'), hint = $('#startHint'); btn.disabled = true;
  const total = picked.reduce((a, f) => a + f.size, 0); let doneBytes = 0, first = null;
  window.onbeforeunload = () => 'الرفع ما خلص';
  try {
    for (const [i, f] of picked.entries()) {
      const job = await uploadOne(f, opts, (rec, msg) => {
        btn.textContent = `جاري الرفع ${Math.floor((doneBytes + rec) / total * 100)}%`;
        hint.textContent = `${picked.length > 1 ? `(${i + 1}/${picked.length}) ` : ''}${f.name} · ${msg}`;
      });
      doneBytes += f.size; first = first || job.id; refreshJobs();
    }
    picked = []; renderPicked();
    await refreshJobs(); openJob(first);
  } catch (e) { toast(e.message); hint.textContent = e.message; btn.disabled = false; }
  finally { btn.textContent = 'ابدأ المعالجة'; window.onbeforeunload = null; }
});

/* ---------- library ---------- */
async function refreshJobs() {
  try { jobs = await api('/api/jobs'); } catch { return; }
  $('#libEmpty').hidden = jobs.length > 0;
  $('#jobs').replaceChildren(...jobs.map(j => {
    const sub = j.status === 'done' ? [j.lang || '', j.duration ? clock(j.duration) : ''].filter(Boolean).join(' · ')
      : j.status === 'error' ? 'تعذّرت المعالجة' : j.status === 'queued' ? 'بالانتظار' : `${Math.round(j.progress || 0)}% · ${(STAGES.find(s => s[0] === j.stage) || [, ''])[1]}`;
    return h('li', { class: 'job' + (j.status === 'error' ? ' err' : ''), tabindex: 0, 'aria-current': String(j.id === current),
      onclick: () => openJob(j.id), onkeydown: e => { if (e.key === 'Enter') openJob(j.id); } },
      h('span', { class: 'ic' }, icon(j.video ? 'video' : 'audio')),
      h('div', {}, h('div', { class: 'nm', dir: 'auto', text: j.name, title: j.name }), h('div', { class: 'sub', text: sub }),
        ['queued', 'running'].includes(j.status) ? h('div', { class: 'mini' }, h('b', { css: { width: (j.progress || 0) + '%' } })) : null));
  }));
  const busy = jobs.some(j => ['queued', 'running'].includes(j.status));
  clearTimeout(pollT);
  if (busy) pollT = setTimeout(tick, 1500);
}
async function tick() { await refreshJobs(); if (current && !result) loadJob(current, true); }

/* ---------- views ---------- */
function showUpload() {
  current = null; result = null; media = null;
  $('#upload').hidden = false; $('#job').hidden = true;
  if (location.hash) history.replaceState(null, '', location.pathname);
  refreshJobs();
}
$('#newBtn').addEventListener('click', showUpload);
$('#home').addEventListener('click', e => { e.preventDefault(); showUpload(); });
function openJob(id) { current = id; result = null; media = null; location.hash = 'job-' + id; loadJob(id); refreshJobs(); }
window.addEventListener('hashchange', () => { const m = location.hash.match(/^#job-([a-f0-9]{32})$/); if (m && m[1] !== current) openJob(m[1]); else if (!m) showUpload(); });

async function loadJob(id, quiet) {
  let j; try { j = await api('/api/jobs/' + id); } catch (e) { if (!quiet) toast(e.message); return showUpload(); }
  if (id !== current) return;
  $('#upload').hidden = true; $('#job').hidden = false;
  $('#jTitle').textContent = j.name; $('#jTitle').dir = 'auto';
  $('#jRun').hidden = !['queued', 'running'].includes(j.status);
  $('#jErr').hidden = j.status !== 'error';
  $('#jDone').hidden = j.status !== 'done';
  $('#jErr').textContent = j.error ? 'تعذّرت المعالجة:\n' + j.error : '';
  if (j.status !== 'done') {
    $('#jChips').replaceChildren();
    $('#jDl').replaceChildren(...(j.status === 'error' ? [retryBtn(id)] : []), delBtn(id));
  }
  if (['queued', 'running'].includes(j.status)) renderRun(j);
  if (j.status === 'done' && !result) { result = j.result; renderResult(j); }
}
function retryBtn(id) {
  return h('a', { href: '#', class: 'main', text: 'إعادة المحاولة', onclick: async e => {
    e.preventDefault();
    try { await api(`/api/jobs/${id}/retry`, { method: 'POST' }); result = null; toast('رجع الملف لقائمة المعالجة'); await refreshJobs(); loadJob(id); }
    catch (err) { toast(err.message); }
  } });
}
function delBtn(id) {
  return h('button', { type: 'button', text: 'حذف', onclick: async () => {
    if (!delBtn.armed) { delBtn.armed = true; toast('اضغط حذف مرة ثانية للتأكيد'); setTimeout(() => delBtn.armed = false, 3000); return; }
    delBtn.armed = false;
    try { await api('/api/jobs/' + id, { method: 'DELETE' }); toast('تم حذف الملف ونتائجه'); showUpload(); } catch (e) { toast(e.message); }
  } });
}
function renderRun(j) {
  $('#jBar').style.width = (j.progress || 0) + '%';
  const idx = STAGES.findIndex(s => s[0] === j.stage);
  $('#jSteps').replaceChildren(...STAGES.map(([k, label], i) =>
    h('li', { class: j.status === 'queued' ? '' : i < idx ? 'ok' : i === idx ? 'on' : '' }, h('i', { text: i < idx ? '✓' : String(i + 1) }), label)));
}

/* ---------- result ---------- */
function renderResult(j) {
  const r = result, base = `/api/jobs/${j.id}/file/`;
  $('#jChips').replaceChildren(
    h('span', { class: 'chip' }, 'المدة ', h('b', { class: 'num', text: clock(r.duration) })),
    h('span', { class: 'chip' }, 'اللغة ', h('b', { text: r.main_lang_name + (r.main_lang_prob ? ` ${Math.round(r.main_lang_prob * 100)}%` : '') })),
    r.stats.langs.length > 1 ? h('span', { class: 'chip' }, 'لغات متعددة ', h('b', { text: String(r.stats.langs.length) })) : null,
    h('span', { class: 'chip' }, 'النوع ', h('b', { text: KIND[r.kind] || KIND.edu })),
    (r.stats.speakers || []).length > 1 ? h('span', { class: 'chip' }, 'المتحدثون ', h('b', { class: 'num', text: String(r.stats.speakers.length) })) : null,
    h('span', { class: 'chip' }, 'الجمل ', h('b', { class: 'num', text: String(r.stats.segments) })),
    h('span', { class: 'chip' }, 'وقت المعالجة ', h('b', { class: 'num', text: clock(r.elapsed) })),
  );
  const a = (file, label, main) => h('a', { href: base + file, class: main ? 'main' : null, text: label, download: '' });
  $('#jDl').replaceChildren(a('all.zip', 'تنزيل الكل', true), a('report.html', 'التقرير'), a('translation.srt', 'ترجمة SRT'), a('original.srt', 'الأصل SRT'), delBtn(j.id));

  const src = `/api/jobs/${j.id}/media`;
  media = j.video ? h('video', { src, controls: true, preload: 'metadata', playsinline: true })
    : h('audio', { src, controls: true, preload: 'metadata' });
  const parts = [media];
  if (!j.video) { const art = h('div', { class: 'art' }); for (let i = 0; i < 90; i++) art.append(h('b', { css: { height: (18 + 82 * Math.abs(Math.sin(i * .5) * Math.cos(i * .13))) + '%' } })); parts.unshift(art); }
  $('#jPlayer').replaceChildren(...parts);

  // tone ribbon (time runs right to left, like the text)
  const tl = $('#jTl'), dur = r.duration || 1;
  tl.replaceChildren(...r.segments.map(s => h('b', { title: `${clock(s.start)} · ${(EMO[s.emotion] || EMO.unknown)[0]}`,
    css: { right: (s.start / dur * 100) + '%', width: Math.max((s.end - s.start) / dur * 100, .2) + '%', background: (EMO[s.emotion] || EMO.unknown)[1] } })), h('i', { id: 'jHead' }));
  tl.setAttribute('aria-valuemax', String(Math.round(dur)));
  const used = [...new Set(r.segments.map(s => s.emotion || 'unknown'))];
  $('#jLegend').replaceChildren(...used.map(k => h('span', { text: (EMO[k] || EMO.unknown)[0], css: { '--c': (EMO[k] || EMO.unknown)[1] } })));

  renderLines(); renderTone(); renderReport(); lastIdx = -2;
  media.addEventListener('timeupdate', onTime);
  media.addEventListener('pause', () => $('#jLive').classList.remove('on'));
  media.addEventListener('seeked', onTime);
  selectTab(store.get('tab', 'text'));
}
function seek(t, play = true) { if (!media) return; media.currentTime = t; if (play) media.play().catch(() => {}); }
$('#jTl').addEventListener('click', e => { const b = e.currentTarget.getBoundingClientRect(); seek((b.right - e.clientX) / b.width * (result?.duration || 0)); });
$('#jTl').addEventListener('keydown', e => { if (!media) return; if (e.key === 'ArrowLeft') seek(media.currentTime + 5, false); if (e.key === 'ArrowRight') seek(media.currentTime - 5, false); });

function highlight(text, q) {
  if (!q) return [text];
  const out = [], low = text.toLowerCase(); let i = 0, k;
  while ((k = low.indexOf(q, i)) !== -1) { out.push(text.slice(i, k), h('mark', { text: text.slice(k, k + q.length) })); i = k + q.length; }
  out.push(text.slice(i)); return out;
}
function renderLines() {
  const q = $('#q').value.trim().toLowerCase();
  const segs = result.segments.map((s, i) => [s, i]).filter(([s]) => !q || s.text.toLowerCase().includes(q) || (s.clean || '').toLowerCase().includes(q) || (s.translation || '').toLowerCase().includes(q));
  const showTag = result.stats.langs.length > 1, multi = (result.stats.speakers || []).length > 1;
  $('#lines').replaceChildren(...(segs.length ? segs.map(([s, i]) => {
    const e = EMO[s.emotion] || EMO.unknown;
    const turn = i > 0 && s.speaker && s.speaker !== result.segments[i - 1].speaker;
    return h('li', { class: 'ln' + (turn ? ' turn' : ''), 'data-i': i, onclick: () => seek(s.start) },
      h('time', { class: 'num' }, clock(s.start), multi ? spkChip(s.speaker) : null, s.emotion ? h('em', { text: e[0], css: { '--c': e[1] } }) : null),
      h('div', { class: 'o', dir: 'auto' }, showTag ? h('span', { class: 'tag', text: s.lang }) : null, ...highlight(s.text, q),
        s.clean ? h('span', { class: 'c', dir: 'auto' }, ...highlight(s.clean, q)) : null),
      h('div', { class: 't', dir: 'auto' }, ...highlight(s.translation || (s.translation === '' ? '—' : ''), q)));
  }) : [h('li', { class: 'none', text: 'لا توجد نتائج' })]));
}
$('#q').addEventListener('input', () => result && renderLines());
let lastIdx = -1;
function onTime() {
  const t = media.currentTime, dur = result.duration || 1;
  $('#jHead').style.right = Math.min(100, t / dur * 100) + '%';
  $('#jTl').setAttribute('aria-valuenow', String(Math.round(t)));
  const idx = result.segments.findIndex(s => t >= s.start && t < s.end + 0.15);
  $('#jLive').classList.toggle('on', !media.paused && idx >= 0);
  if (idx === lastIdx) return; lastIdx = idx;
  renderLive(idx);
  document.querySelectorAll('.ln.now').forEach(el => el.classList.remove('now'));
  if (idx < 0) return;
  const el = document.querySelector(`.ln[data-i="${idx}"]`);
  if (el) { el.classList.add('now'); if ($('#follow').checked && !media.paused) el.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); }
}

function renderLive(idx) {
  const live = $('#jLive'), s = result.segments[idx];
  live.classList.toggle('gap', !s);
  if (!s) { $('#lvC').textContent = ''; $('#lvTone').textContent = 'صمت'; $('#lvPct').textContent = ''; $('#lvMeter').style.width = '0%'; $('#lvDot').style.background = EMO.unknown[1]; return; }
  const e = EMO[s.emotion] || EMO.unknown, pct = Math.round((s.emotion_score || 0) * 100);
  $('#lvDot').style.background = e[1]; live.style.setProperty('--lc', e[1]);
  $('#lvTone').textContent = s.emotion ? e[0] : 'غير محللة';
  const who = $('#lvWho'); who.replaceChildren(...((result.stats.speakers || []).length > 1 ? [spkChip(s.speaker), ' النبرة الآن'] : ['النبرة الآن']));
  $('#lvMeter').style.width = pct + '%'; $('#lvMeter').style.background = e[1];
  $('#lvPct').textContent = pct ? pct + '%' : '';
  $('#lvO').textContent = s.text;
  $('#lvC').textContent = s.clean || '';
  $('#lvT').textContent = s.translation || '';
}

function bars(items, label, color) {
  return items.map(it => h('div', { class: 'hb' }, h('span', { text: label(it) }), h('i', {}, h('b', { css: { width: it.pct + '%', background: color(it) } })), h('em', { text: it.pct + '%' })));
}
function renderTone() {
  const st = result.stats;
  $('#emoBars').replaceChildren(...(st.emotions.length ? bars(st.emotions, e => (EMO[e.key] || EMO.other)[0], e => (EMO[e.key] || EMO.other)[1]) : [h('p', { class: 'hint', text: 'تحليل النبرة غير متوفر لهذا الملف.' })]));
  $('#langBars').replaceChildren(...bars(st.langs, l => l.name, () => 'var(--teal)'));
  const sp = st.speakers || [];
  $('#spkBox').hidden = sp.length < 2;
  $('#spkBars').replaceChildren(...bars(sp, x => `متحدث ${x.id}${x.tone_label ? ' · ' + (EMO[x.tone] || EMO.other)[0] : ''}`, x => spkColor(x.id)));
  const notable = result.segments.filter(s => s.emotion && !['neutral', 'unknown', 'other'].includes(s.emotion) && (s.emotion_score || 0) >= 0.55)
    .sort((a, b) => b.emotion_score - a.emotion_score).slice(0, 12).sort((a, b) => a.start - b.start);
  $('#moments').replaceChildren(...(notable.length ? notable.map(s => {
    const e = EMO[s.emotion];
    return h('li', { css: { '--c': e[1] }, onclick: () => { selectTab('text'); seek(s.start); } },
      h('time', { text: clock(s.start) }), h('div', {}, h('strong', {}, (st.speakers || []).length > 1 ? spkChip(s.speaker) : '', ` ${e[0]} · ${Math.round(s.emotion_score * 100)}%`), h('span', { dir: 'auto', text: s.translation || s.text })));
  }) : [h('li', { css: { '--c': EMO.neutral[1] } }, h('span', {}), h('span', { text: 'النبرة مستقرة، لا توجد لحظات لافتة.' }))]));
}

/* safe mini-markdown: builds DOM nodes, timestamps like (03:12) become seek links */
function inline(text) {
  const out = [];
  for (const part of text.split(/(\*\*[^*]+\*\*|\(?\b\d{1,2}:\d{2}(?::\d{2})?\b\)?)/g)) {
    if (!part) continue;
    const bold = part.match(/^\*\*(.+)\*\*$/), ts = part.match(/(\d{1,2}):(\d{2})(?::(\d{2}))?/);
    if (bold) out.push(h('strong', { text: bold[1] }));
    else if (ts && /^\(?\d/.test(part)) {
      const sec = ts[3] ? (+ts[1]) * 3600 + (+ts[2]) * 60 + (+ts[3]) : (+ts[1]) * 60 + (+ts[2]);
      out.push(h('span', { class: 'ts', role: 'button', tabindex: 0, text: part, onclick: () => seek(sec), onkeydown: e => { if (e.key === 'Enter') seek(sec); } }));
    } else out.push(part);
  }
  return out;
}
function renderReport() {
  const box = $('#report'); box.replaceChildren(); box.classList.toggle('blank', !result.summary);
  if (!result.summary) box.append(h('p', { text: 'الشرح والتقرير غير متوفر لهذا الملف. يحتاج نموذج التقرير المحلي يكون شغالاً (Ollama).' }));
  let list = null;
  for (const raw of (result.summary || '').split('\n')) {
    const line = raw.trim(), b = line.match(/^[-*•]\s+(.*)/);
    if (b) { if (!list) box.append(list = h('ul')); list.append(h('li', {}, ...inline(b[1]))); continue; }
    list = null;
    if (/^#+\s*/.test(line)) box.append(h('h3', { text: line.replace(/^#+\s*/, '') }));
    else if (line) box.append(h('p', {}, ...inline(line)));
  }
  $('#notes').replaceChildren(...result.notes.map(n => h('li', { text: n })));
}

/* ---------- tabs & keys ---------- */
function selectTab(t) {
  for (const b of $('#tabs').children) b.setAttribute('aria-selected', String(b.dataset.t === t));
  document.querySelectorAll('.pane').forEach(p => p.hidden = p.dataset.p !== t);
  store.set('tab', t);
}
$('#tabs').addEventListener('click', e => { const b = e.target.closest('button'); if (b) selectTab(b.dataset.t); });
document.addEventListener('keydown', e => {
  if (!media || $('#job').hidden || /INPUT|SELECT|TEXTAREA|VIDEO|AUDIO/.test(document.activeElement?.tagName || '')) return;
  if (e.code === 'Space') { e.preventDefault(); media.paused ? media.play().catch(() => {}) : media.pause(); }
});

/* ---------- start ---------- */
loadInfo().then(() => {
  const m = location.hash.match(/^#job-([a-f0-9]{32})$/);
  m ? openJob(m[1]) : refreshJobs();
});
}
