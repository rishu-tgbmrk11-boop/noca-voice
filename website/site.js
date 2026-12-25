{
const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)], root = document.documentElement;
const still = matchMedia('(prefers-reduced-motion: reduce)').matches, android = /Android/i.test(navigator.userAgent), onPhone = android || /iPhone|iPad/i.test(navigator.userAgent);
const T = JSON.parse($('#speech').textContent);                 // what it says, in the language of the page
const wait = ms => new Promise(ok => setTimeout(ok, still ? 0 : ms));
const line = $('#line'), ptr = $('#ptr'), bubble = $('#bubble'), box = $('#asks'), paper = $('#paper'), call = $('#call'), wave = $('.bigwave');

// ---- its hand: a pointer that really goes there ----
let px = innerWidth * .7, py = innerHeight * .6, job = 0;
const put = (x, y, ms) => { px = x; py = y; ptr.style.transition = ms ? `transform ${ms}ms cubic-bezier(.45,.05,.2,1)` : 'none'; ptr.style.transform = `translate(${x}px,${y}px)`; };
const go = async (x, y) => { ptr.classList.add('on'); const far = Math.hypot(x - px, y - py), ms = still ? 0 : Math.min(950, 260 + far * .7); put(x, y, ms); await wait(ms + 40); };
const press = async () => { ptr.classList.remove('tap'); void ptr.offsetWidth; ptr.classList.add('tap'); await wait(230); };
const onto = async el => { const r = el.getBoundingClientRect(); await go(r.left + Math.min(r.width * .5, 120), r.top + r.height * .55); await press(); };
const tell = text => { bubble.textContent = text; bubble.classList.add('on'); clearTimeout(tell.t); tell.t = setTimeout(() => bubble.classList.remove('on'), 2600 + text.length * 62); };
const done = () => { clearTimeout(done.t); done.t = setTimeout(() => ptr.classList.remove('on'), 2400); };

// ---- the lock: nothing goes on before a yes ----
const ask = question => new Promise(ok => {
  $('p', box).textContent = question; box.classList.add('on'); box.inert = false; $('button', box).focus({ preventScroll: true });
  const end = yes => { box.classList.remove('on'); box.inert = true; ok(yes); };
  $$('button', box).forEach((b, i) => b.onclick = () => end(i === 0)); box.onkeydown = e => { if (e.key === 'Escape') end(false); };
});

// ---- what this page can do ----
const COLOURS = { red: '#ff6242', orange: '#ff8c42', yellow: '#ffd05c', green: '#8fd694', blue: '#9cc0ff', purple: '#c5a3ff', pink: '#ffb5d2', white: '#ffffff', black: '#1d0d09', grey: '#cfc8c5' };
const undo = [], here = () => $$('header,main > section,footer').find(s => s.getBoundingClientRect().bottom > innerHeight * .45) || $('header');
const paint = (el, c) => { const was = el.getAttribute('style') || '', dark = c === COLOURS.black; undo.push(() => el.setAttribute('style', was)); el.style.background = c; el.style.color = dark ? '#fff1ec' : '#1d0d09'; el.style.colorScheme = dark ? 'dark' : 'light'; el.style.setProperty('--chalk', c === COLOURS.white ? '#ff6242' : '#fff'); };
const show = async id => { const from = scrollY; undo.push(() => scrollTo({ top: from, behavior: still ? 'auto' : 'smooth' })); const el = $('#' + id), link = $$('.links a,.cta a').find(a => a.getAttribute('href') === '#' + id && a.offsetParent); if (link && link.getBoundingClientRect().top > 0) await onto(link); el.scrollIntoView({ behavior: still ? 'auto' : 'smooth' }); unfold(id); await wait(700); const h = $('h2', el); if (h) { const r = h.getBoundingClientRect(); await go(r.left + 40, Math.min(innerHeight - 60, r.bottom + 14)); } };
const SHAPES = {
  house: ['M10 60 L10 98 L90 98 L90 60', 'M2 62 L50 18 L98 62', 'M40 98 L40 70 L58 70 L58 98', 'M66 72 L80 72 L80 84 L66 84 Z', 'M72 36 L72 20 L80 20 L80 44'],
  heart: ['M50 92 C18 66 4 48 10 30 C16 12 40 12 50 34 C60 12 84 12 90 30 C96 48 82 66 50 92'],
  sun: ['M50 30 A20 20 0 1 1 49.9 30', 'M50 18 L50 6', 'M50 94 L50 82', 'M18 50 L6 50', 'M94 50 L82 50', 'M27 27 L19 19', 'M81 81 L73 73', 'M73 27 L81 19', 'M19 81 L27 73'],
  smile: ['M50 8 A42 42 0 1 1 49.9 8', 'M35 36 L35 46', 'M65 36 L65 46', 'M28 60 C36 78 64 78 72 60'],
  star: ['M50 6 L61 38 L95 38 L67 58 L78 92 L50 71 L22 92 L33 58 L5 38 L39 38 Z'],
};
const draw = async (name, me) => {
  scrollTo({ top: 0, behavior: 'auto' }); paper.innerHTML = '';
  const r = paper.getBoundingClientRect(), k = r.width / 100;
  for (const d of SHAPES[name]) {
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', d); paper.append(p);
    const n = p.getTotalLength(), at = v => { const q = p.getPointAtLength(v); return [r.left + q.x * k, r.top + q.y * k]; };
    p.style.strokeDasharray = n; p.style.strokeDashoffset = still ? 0 : n; if (still) continue;
    await go(...at(0));
    const t0 = performance.now(), ms = Math.max(160, n * 5.2);
    await new Promise(ok => { const f = t => { const v = Math.min(1, (t - t0) / ms); p.style.strokeDashoffset = n * (1 - v); put(...at(n * v), 0); v < 1 && me === job ? requestAnimationFrame(f) : ok(); }; requestAnimationFrame(f); });
    if (me !== job) return;
  }
  undo.push(() => paper.innerHTML = '');
};
const sum = m => { const a = +m[1].replace(/,/g, ''), b = +m[3].replace(/,/g, ''), o = m[2]; return /times|x|×|\*|into|गुणा/.test(o) ? a * b : /plus|\+|and|जोड़/.test(o) ? a + b : /minus|-|less|घटा/.test(o) ? a - b : a / b; };
const PLACES = T.places.map(([w, id]) => [new RegExp(w, 'i'), id]);
const DO = [
  [/^(stop|undo|go back|wrong|रुको|वापस)/i, async () => { const u = undo.pop(); if (u) u(); return u ? T.undone : T.nothing; }],
  [/(\d[\d,.]*)\s*(times|x|×|\*|into|plus|\+|minus|-|divided by|by|\/|गुणा|जोड़|घटा)\s*(\d[\d,.]*)/i, async m => T.sum.replace('%', (+sum(m).toFixed(4)).toLocaleString('en'))],
  [/\b(draw|paint|sketch)\b|बनाओ|बना दो/i, async (m, t, me) => { const s = [['house', /house|home|घर/i], ['heart', /heart|love|दिल/i], ['sun', /sun|सूरज/i], ['star', /star|तारा/i], ['smile', /smil|face|happy|चेहरा/i]].find(([, w]) => w.test(t)); if (!s) return T.shapes; await draw(s[0], me); return T.drawn; }],
  [/\b(send|mail|email|message|write to|text)\b|भेजो|भेज दो|मेल/i, async (m, t) => { const who = ((t.match(/\bto\s+(?!a\b|the\b|my\b|an\b)([\p{L}']+)/iu) || t.match(/\b(?:text|mail|message|email)\s+(?!to\b|a\b|the\b|my\b|an\b)([\p{L}']+)/iu) || t.match(/([\p{L}\p{M}]+)\s+को/u) || [])[1] || T.name).replace(/'s$/, ''); const yes = await ask(T.send.replace('%', who[0].toUpperCase() + who.slice(1))); return yes ? T.sent : T.kept; }],
  [/\b(delete|remove|buy|pay|order|install)\b|मिटा|डिलीट|खरीद/i, async () => await ask(T.risky) ? T.riskyYes : T.kept],
  [/\b(bigger|larger|big|zoom in)\b|बड़ा/i, async () => { const z = +(root.style.fontSize.replace('%', '') || 100), was = document.body.style.zoom; undo.push(() => document.body.style.zoom = was); document.body.style.zoom = Math.min(1.5, (+was || 1) + .15); return T.bigger; }],
  [/\b(smaller|tiny|zoom out)\b|छोटा/i, async () => { const was = document.body.style.zoom; undo.push(() => document.body.style.zoom = was); document.body.style.zoom = Math.max(.7, (+was || 1) - .15); return T.smaller; }],
  [/\b(lights? off|turn off the light|dark|night)\b|अंधेरा|लाइट बंद/i, async () => { const was = root.style.colorScheme; undo.push(() => root.style.colorScheme = was); root.style.colorScheme = 'dark'; return T.dark; }],
  [/\b(lights? on|turn on the light|light mode|bright|day)\b|उजाला/i, async () => { const was = root.style.colorScheme; undo.push(() => root.style.colorScheme = was); root.style.colorScheme = 'light'; return T.light; }],
  [/\b(read|speak|say it aloud|listen)\b|पढ़/i, async () => { const s = here(), words = [$('h1,h2', s), $('p', s)].filter(Boolean).map(e => e.textContent).join('. '); if (!('speechSynthesis' in window)) return T.mute; speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(words); u.lang = T.lang; speechSynthesis.speak(u); undo.push(() => speechSynthesis.cancel()); return T.reading; }],
  [/\bhindi\b|हिंदी|हिन्दी|\benglish\b|अंग्रेज/i, async () => { const a = $('#other'); await onto(a.offsetParent ? a : line); location.href = a.href; return T.moment; }],
  [new RegExp(Object.keys(COLOURS).concat('gray', 'golden', 'gold', 'violet', 'lal', 'neela').join('|') + '|लाल|नीला|नीली|पीला|हरा|गुलाबी|काला|सफेद', 'i'), async (m) => { const w = m[0].toLowerCase(), c = COLOURS[w] || COLOURS[{ gray: 'grey', gold: 'yellow', golden: 'yellow', violet: 'purple', lal: 'red', neela: 'blue', 'लाल': 'red', 'नीला': 'blue', 'नीली': 'blue', 'पीला': 'yellow', 'हरा': 'green', 'गुलाबी': 'pink', 'काला': 'black', 'सफेद': 'white' }[w]]; const s = here(), r = s.getBoundingClientRect(); await go(innerWidth * .78, Math.max(120, Math.min(innerHeight - 90, r.top + r.height * .5))); await press(); paint(s, c); return T.coloured; }],
  [/\b(time|clock)\b|समय|कितने बजे/i, async () => T.time.replace('%', new Date().toLocaleTimeString(T.lang, { hour: 'numeric', minute: '2-digit' }))],
  [/\b(hello|hi|hey|namaste|thank)\b|नमस्ते|धन्यवाद/i, async () => T.hello],
];
let busy = false;
const obey = async (text, mine = true) => {
  text = text.trim().replace(/^(hey |ok(ay)? )?(jarvis|जार्विस)[ ,]*/i, ''); if (!text) return;
  const me = ++job; busy = true; root.classList.add('works'); if (mine) tell('\u201c' + text + '\u201d');
  let said = null;
  try {
    const place = PLACES.find(([w]) => w.test(text)), act = DO.find(([w]) => w.test(text));
    if (act && !(place && /^\W*(what|how|is|where|which|why|show|take|go|kya|क्या|कैसे|कितना)/i.test(text) && !/\d/.test(text))) said = await act[1](text.match(act[0]), text, me);
    else if (place) { await show(place[1]); said = T.here; }
    else said = T.unknown;
  } finally { if (me === job) { busy = false; root.classList.remove('works'); done(); } }
  if (me === job && said && mine) tell(said);
};

// ---- the giant line: type into it, or speak ----
const fit = () => { line.style.height = 'auto'; line.style.height = line.scrollHeight + 'px'; };
let own = false;
const mineNow = () => { if (own) return; own = true; job++; line.value = ''; line.classList.remove('auto'); wave.classList.remove('talk'); fit(); };
line.addEventListener('focus', mineNow); line.addEventListener('input', fit); addEventListener('resize', fit);
const submit = () => { const t = line.value; if (!t.trim()) return line.focus(); line.blur(); obey(t); };
line.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
$('#cmd').addEventListener('submit', e => { e.preventDefault(); submit(); });
$$('[data-say]').forEach(b => b.addEventListener('click', () => { mineNow(); line.value = b.dataset.say; fit(); obey(b.dataset.say); }));
const Ears = window.SpeechRecognition || window.webkitSpeechRecognition;
const hear = () => {
  mineNow();
  if (!Ears) { tell(T.typeIt); return line.focus(); }
  const e = new Ears(); e.lang = T.ears; e.interimResults = true; root.classList.add('hears'); wave.classList.add('talk'); tell(T.listening);
  let last = '';
  e.onresult = x => { last = [...x.results].map(r => r[0].transcript).join(''); line.value = last; fit(); bubble.textContent = last; };
  e.onerror = x => tell(x.error === 'not-allowed' ? T.noMic : T.nothingHeard); e.onend = () => { root.classList.remove('hears'); wave.classList.remove('talk'); if (last) obey(last); };
  try { e.start(); } catch { root.classList.remove('hears'); }
};
$$('.mic').forEach(b => b.addEventListener('click', hear));
call.addEventListener('click', () => { if (Ears) hear(); else { scrollTo({ top: 0 }); line.focus(); } });
new IntersectionObserver(([e]) => call.classList.toggle('on', !e.isIntersecting)).observe($('#cmd'));

// Until somebody takes over, the page shows by itself what it can do
const write = async (t, me) => { line.value = ''; wave.classList.add('talk'); for (const c of t) { if (own || me !== turn) return false; line.value += c; fit(); await wait(58); } wave.classList.remove('talk'); await wait(420); return !own && me === turn; };
let turn = 0, seen = true;
const perform = async () => {
  const me = ++turn; line.classList.add('auto');
  for (let i = 0; !own && me === turn; i++) {
    const t = T.show[i % T.show.length];
    if (!await write(t, me)) return;
    await obey(t, false); await wait(1900); if (own || me !== turn) return;
    if (/draw|बनाओ/.test(t)) { await wait(900); paper.innerHTML = ''; }
  }
};
if (still) { line.value = T.show[0]; fit(); line.classList.add('auto'); }
else { new IntersectionObserver(([e]) => { const was = seen; seen = e.isIntersecting; if (own) return; if (!seen) { turn++; job++; ptr.classList.remove('on'); } else if (!was) perform(); }).observe($('.hero')); setTimeout(perform, 700); }

// ---- the rest of the page ----
if (!still && 'IntersectionObserver' in window) { root.classList.add('moves'); const o = new IntersectionObserver(es => es.forEach(e => e.isIntersecting && (e.target.classList.add('in'), o.unobserve(e.target))), { threshold: .35 }); $$('.six li,.script p,.wall').forEach(e => o.observe(e)); }
const films = new IntersectionObserver(es => es.forEach(e => e.isIntersecting && !still ? e.target.play().catch(() => {}) : e.target.pause()), { threshold: .3 }); $$('video[data-loop]').forEach(v => films.observe(v));
if (android) for (const c of $$('.cta')) c.append(c.firstElementChild);
$$('.cta').forEach(c => { c.firstElementChild.className = 'btn'; c.lastElementChild.className = 'btn line2'; });
if (onPhone) $$('#laptop .setup .know').forEach(k => { const b = document.createElement('button'); b.className = 'btn'; b.textContent = T.share; b.onclick = async () => { const url = location.href.split('#')[0] + '#laptop'; try { await navigator.share({ title: 'noca-voice', url }); } catch (x) { if (x.name !== 'AbortError') { await navigator.clipboard?.writeText(url); b.textContent = T.copied; } } }; k.before(b); });
else $('#apk').classList.add('withcode');
fetch(T.base + 'phone.json').then(r => r.json()).then(j => { if (!j.url.startsWith('https://github.com/rishu-tgbmrk11-boop/noca-voice/releases/download/')) return; $$('[data-apk]').forEach(a => a.href = j.url); $$('[data-version]').forEach(v => v.textContent = j.name); }).catch(() => {});
$$('.copy').forEach(b => { const name = b.textContent; b.addEventListener('click', async () => { const code = b.previousElementSibling; try { await navigator.clipboard.writeText(code.textContent); b.textContent = T.copied; } catch { getSelection().selectAllChildren(code); b.textContent = 'Ctrl+C'; } setTimeout(() => b.textContent = name, 2500); }); });
const links = $('#links'), menu = $('#menu'), open = on => { links.classList.toggle('open', on); menu.setAttribute('aria-expanded', on); };
menu.addEventListener('click', () => open(!links.classList.contains('open'))); links.addEventListener('click', () => open(false));
document.addEventListener('keydown', e => { if (e.key === 'Escape') { open(false); if (busy) job++; } });
if (matchMedia('(max-width:700px)').matches) $$('.fold').forEach(d => d.open = false);      // long parts are folded up on a small screen
function unfold(id) { const d = /^[\w-]+$/.test(id || '') && $('#' + id); if (d) (d.matches('details') ? d : $('.fold', d) || d).open = true; }
addEventListener('hashchange', () => unfold(location.hash.slice(1))); unfold(location.hash.slice(1));
}
