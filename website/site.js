{
const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)], root = document.documentElement;
const still = matchMedia('(prefers-reduced-motion: reduce)').matches, android = /Android/i.test(navigator.userAgent), onPhone = android || /iPhone|iPad/i.test(navigator.userAgent);
const T = JSON.parse($('#speech').textContent);                 // what it says, in the language of the page
const wait = ms => new Promise(ok => setTimeout(ok, still ? 0 : ms));
(/look=calm/.test(location.search) ? ['glass', 'calm'] : /look=glass/.test(location.search) ? ['glass'] : []).forEach(n => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = T.base + n + '.css'; document.head.append(l); }); if (/look=/.test(location.search)) $('#other').href += location.search;   // only to try the looks
const line = $('#line'), ptr = $('#ptr'), bubble = $('#bubble'), box = $('#asks'), call = $('#call'), wave = $('.bigwave');

// ---- its hand: a pointer that really goes there ----
let px = innerWidth * .7, py = innerHeight * .6, job = 0;
const put = (x, y, ms) => { px = x; py = y; ptr.style.transition = ms ? `transform ${ms}ms cubic-bezier(.45,.05,.2,1)` : 'none'; ptr.style.transform = `translate(${x}px,${y}px)`; };
const go = async (x, y) => { ptr.classList.add('on'); const far = Math.hypot(x - px, y - py), ms = still ? 0 : Math.min(950, 260 + far * .7); put(x, y, ms); await wait(ms + 40); };
const press = async () => { ptr.classList.remove('tap'); void ptr.offsetWidth; ptr.classList.add('tap'); await wait(230); };
const onto = async el => { const r = el.getBoundingClientRect(); await go(r.left + Math.min(r.width * .5, 120), r.top + r.height * .55); await press(); };
// On the first screen the answer stands next to the button, where nothing else is; further down, above the round button.
const place = () => { const b = $('.doit .btn').getBoundingClientRect(), room = $('#cmd').getBoundingClientRect().right - b.right - 20; const near = b.top > 60 && b.bottom < innerHeight && room > 240; bubble.classList.toggle('near', near); bubble.style.cssText = near ? `left:${b.right + 16}px;top:${b.top + b.height / 2}px;max-width:${Math.min(room, 420)}px` : ''; };
addEventListener('scroll', () => { if (bubble.classList.contains('on')) place(); }, { passive: true });
const tell = text => { place(); bubble.textContent = text; bubble.classList.add('on'); clearTimeout(tell.t); tell.t = setTimeout(() => bubble.classList.remove('on'), 2600 + text.length * 62); };
const done = () => { clearTimeout(done.t); done.t = setTimeout(() => ptr.classList.remove('on'), 2400); };

// ---- the lock: nothing goes on before a yes ----
const ask = question => new Promise(ok => {
  $('p', box).textContent = question; box.classList.add('on'); box.inert = false; $('button', box).focus({ preventScroll: true });
  const end = yes => { box.classList.remove('on'); box.inert = true; ok(yes); };
  $$('button', box).forEach((b, i) => b.onclick = () => end(i === 0)); box.onkeydown = e => { if (e.key === 'Escape') end(false); };
});

// ---- what this page can do ----
const undo = [], here = () => $$('header,main > section,footer').find(s => s.getBoundingClientRect().bottom > innerHeight * .45) || $('header');
const show = async id => { const from = scrollY; undo.push(() => scrollTo({ top: from, behavior: still ? 'auto' : 'smooth' })); const el = $('#' + id), link = $$('.links a,.cta a').find(a => a.getAttribute('href') === '#' + id && a.offsetParent); if (link && link.getBoundingClientRect().top > 0) await onto(link); el.scrollIntoView({ behavior: still ? 'auto' : 'smooth' }); unfold(id); await wait(700); const h = $('h2', el); if (h) { const r = h.getBoundingClientRect(); await go(r.left + 40, Math.min(innerHeight - 60, r.bottom + 14)); } };

// ---- real work, shown on the page: files, mail, the web, a form, the phone ----
const desk = $('#desk'), D = T.desk;
const win = (name, inner, cls) => { const w = document.createElement('div'); w.className = 'w ' + cls; w.innerHTML = '<b></b><div>' + inner + '</div>'; $('b', w).textContent = name; $$('[data-t]', w).forEach(e => e.textContent = D[e.dataset.t]); desk.append(w); return w; };
const Over = class extends Error {};
const step = async (me, ms) => { await wait(ms); if (me !== job) throw new Over(); };
const at = async (me, el) => { if (me !== job) throw new Over(); await onto(el); if (me !== job) throw new Over(); };
const typeIn = async (me, el, text, ms = 34) => { el.classList.add('typing'); for (const c of still ? [text] : text) { el.textContent += c; await step(me, ms); } el.classList.remove('typing'); };
const may = async (me, question, mine, button) => {     // a visitor answers; in the show, it is answered after a moment
  if (mine) return ask(question);
  const q = win('', '<p></p><i class="y" data-t="yes"></i><i data-t="no"></i>', 'q'); $('p', q).textContent = question; await step(me, 1300); await at(me, $('.y', q)); q.remove(); return true;
};
const STORIES = {
  async mail(me, mine, who) {
    const files = win(D.files, D.fileList.map(f => `<p class="f"><i></i><span></span></p>`).join(''), 'files'); $$('.f span', files).forEach((e, n) => e.textContent = D.fileList[n]);
    await step(me, 650); const f = $$('.f', files)[2]; await at(me, f); f.classList.add('hit'); await step(me, 450);
    const m = win(D.mail, '<p class="wrow"><span data-t="to"></span> <em></em></p><p class="txt"></p><p class="clip" hidden></p><u data-t="sendIt"></u>', 'wmail'); $('em', m).textContent = who; await step(me, 500);
    await typeIn(me, $('.txt', m), D.letter.replace('%', who)); const c = $('.clip', m); c.textContent = D.fileList[2]; c.hidden = false; await step(me, 500);
    await at(me, $('u', m)); const yes = await may(me, D.askMail.replace('%', who), mine); if (yes) { $('u', m).textContent = D.sent; $('u', m).classList.add('ok'); } return yes ? T.sent : T.kept;
  },
  async news(me) {
    const b = win(D.web, '<p class="url"></p>' + '<p class="n"><i></i><i></i></p>'.repeat(5), 'web'); await typeIn(me, $('.url', b), D.search, 26);
    for (const n of $$('.n', b)) { await step(me, 330); n.classList.add('hit'); }
    const t = win(D.note, '<p class="n"><i></i></p>'.repeat(5), 'wnote'); for (const n of $$('.n', t)) { n.classList.add('in'); await step(me, 210); }
    const i = document.createElement('p'); i.className = 'icon2'; i.textContent = D.noteFile; desk.append(i); return D.saved;
  },
  async form(me) {
    const f = win(D.form, D.fields.map(() => '<p class="wrow"><span></span><em></em></p>').join('') , 'form'); $$('.wrow span', f).forEach((e, n) => e.textContent = D.fields[n][0]);
    const l = win(D.letterTitle, '<p class="txt"></p>', 'letter'); (async () => { for (const c of D.yourText) { if (me !== job) return; $('.txt', l).textContent += c; await wait(70); } })();   // the visitor's own letter goes on, whatever happens to the form
    for (const [n, e] of $$('.wrow em', f).entries()) { await step(me, 350); await typeIn(me, e, D.fields[n][1], 42); } await step(me, 700); f.classList.add('ready'); return D.formDone;
  },
  async phone(me, mine) {
    const p = win(D.dad, '<p class="wmsg" data-t="when"></p><p class="wsay"></p><u></u>', 'ph'); await step(me, 800); await at(me, $('.wsay', p)); await typeIn(me, $('.wsay', p), D.late, 48); await at(me, $('u', p));
    const yes = await may(me, D.askDad, mine); if (yes) { const m = document.createElement('p'); m.className = 'wmsg mine'; m.textContent = D.late; $('.wsay', p).before(m); $('.wsay', p).textContent = ''; } return yes ? T.sent : T.kept;
  },
};
const work = async (name, me, mine, who = T.name) => { desk.innerHTML = ''; if (mine) scrollTo({ top: 0, behavior: still ? 'auto' : 'smooth' }); try { return await STORIES[name](me, mine, who); } catch (e) { if (!(e instanceof Over)) throw e; } };
const sum = m => { const a = +m[1].replace(/,/g, ''), b = +m[3].replace(/,/g, ''), o = m[2]; return /times|x|×|\*|into|गुणा/.test(o) ? a * b : /plus|\+|and|जोड़/.test(o) ? a + b : /minus|-|less|घटा/.test(o) ? a - b : a / b; };
const PLACES = T.places.map(([w, id]) => [new RegExp(w, 'i'), id]);
const DO = [
  [/^(stop|wait|रुको|बस)/i, async () => { if ('speechSynthesis' in window) speechSynthesis.cancel(); return T.stopped; }],
  [/^(undo|go back|wrong|वापस)/i, async () => { const u = undo.pop(); if (u) u(); return u ? T.undone : T.nothing; }],
  [/(\d[\d,.]*)\s*(times|x|×|\*|into|plus|\+|minus|-|divided by|by|\/|गुणा|जोड़|घटा)\s*(\d[\d,.]*)/i, async m => T.sum.replace('%', (+sum(m).toFixed(4)).toLocaleString('en'))],
  [/\b(form|fill|while i)\b|फ़ॉर्म|फॉर्म|भर/i, async (m, t, me, mine) => work('form', me, mine)],
  [/\b(news|headlines|search|look up|research|google)\b|ख़बर|खबर|न्यूज़|न्यूज/i, async (m, t, me, mine) => work('news', me, mine)],
  [/\b(text|sms|whatsapp|dad|mom|mum)\b|पापा|मम्मी|मैसेज/i, async (m, t, me, mine) => work('phone', me, mine)],
  [/\b(mail|email|send|resume|cv|letter|write to|file)\b|भेज|मेल|रिज़्यूमे|रिज्यूमे/i, async (m, t, me, mine) => { const who = ((t.match(/\bto\s+(?!a\b|the\b|my\b|an\b)([\p{L}']+)/iu) || t.match(/([\p{L}\p{M}]+)\s+को/u) || [])[1] || T.name).replace(/'s$/, ''); return work('mail', me, mine, who[0].toUpperCase() + who.slice(1)); }],
  [/\b(delete|remove|buy|pay|order|install)\b|मिटा|डिलीट|खरीद/i, async () => await ask(T.risky) ? T.riskyYes : T.kept],
  [/\b(lights? off|turn off the light|dark|night)\b|अंधेरा|लाइट बंद/i, async () => { const was = root.style.colorScheme; undo.push(() => root.style.colorScheme = was); root.style.colorScheme = 'dark'; return T.dark; }],
  [/\b(lights? on|turn on the light|light mode|bright|day)\b|उजाला/i, async () => { const was = root.style.colorScheme; undo.push(() => root.style.colorScheme = was); root.style.colorScheme = 'light'; return T.light; }],
  [/\b(read|speak|say it aloud|listen)\b|पढ़/i, async () => { const s = here(), words = [$('h1,h2', s), $('p', s)].filter(Boolean).map(e => e.textContent).join('. '); if (!('speechSynthesis' in window)) return T.mute; speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(words); u.lang = T.lang; speechSynthesis.speak(u); undo.push(() => speechSynthesis.cancel()); return T.reading; }],
  [/\bhindi\b|हिंदी|हिन्दी|\benglish\b|अंग्रेज/i, async () => { const a = $('#other'); await onto(a.offsetParent ? a : line); location.href = a.href; return T.moment; }],
  [/\b(time|clock)\b|समय|कितने बजे/i, async () => T.time.replace('%', new Date().toLocaleTimeString(T.lang, { hour: 'numeric', minute: '2-digit' }))],
  [/\b(hello|hi|hey|namaste|thank)\b|नमस्ते|धन्यवाद/i, async () => T.hello],
];
let busy = false;
const obey = async (text, mine = true) => {
  text = text.trim().replace(/^(hey |ok(ay)? )?(jarvis|जार्विस)[ ,]*/i, ''); if (!text) return;
  const me = ++job; busy = true; root.classList.add('works'); if (mine && scrollY > 200) tell('\u201c' + text + '\u201d');
  let said = null;
  try {
    const place = PLACES.find(([w]) => w.test(text)), act = DO.find(([w]) => w.test(text));
    if (act && !(place && /^\W*(what|how|is|where|which|why|show|take|go|kya|क्या|कैसे|कितना)/i.test(text) && !/\d/.test(text))) said = await act[1](text.match(act[0]), text, me, mine);
    else if (place) { await show(place[1]); said = T.here; }
    else said = T.unknown;
  } finally { if (me === job) { busy = false; root.classList.remove('works'); done(); } }
  if (me === job && said && mine) tell(said);
};

// ---- the giant line: type into it, or speak ----
const fit = () => { line.style.height = 'auto'; line.style.height = line.scrollHeight + 'px'; };
let own = false;
const mineNow = () => { if (own) return; own = true; job++; line.value = ''; desk.innerHTML = ''; line.classList.remove('auto'); wave.classList.remove('talk'); fit(); };
line.addEventListener('focus', mineNow); line.addEventListener('input', fit); addEventListener('resize', fit);
const submit = () => { const t = line.value; if (!t.trim()) return line.focus(); mineNow(); line.value = t; fit(); line.blur(); obey(t); };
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
    await obey(t, false); await wait(2300); if (own || me !== turn) return;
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
