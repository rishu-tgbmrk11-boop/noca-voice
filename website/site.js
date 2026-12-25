{
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)], body = document.body, lap = $('#lap'), pho = $('#pho');
const still = matchMedia('(prefers-reduced-motion: reduce)').matches, android = /Android/i.test(navigator.userAgent), onPhone = android || /iPhone|iPad/i.test(navigator.userAgent);

const PTR = '<svg class="ptr" viewBox="0 0 24 24"><path d="M4 2l15 11-7 1.2L8.6 21z"/></svg>', DOT = '<div class="dot"></div>';
const desk = (more = '') => `<div class="icon dir" style="top:4%">Biology</div><div class="icon dir" style="top:24%">Photos</div>${more}<div class="bar"><i></i><i></i><i></i><i></i></div>${PTR}`;
const top_ = '<div class="st"><span>4:05</span><span>82%</span></div>', home = () => `${top_}<div class="home">${'<i></i>'.repeat(10)}<i class="aim"></i><i></i></div>${DOT}`;
let run = 0;
const wait = (ms, me) => new Promise((ok, no) => setTimeout(() => me === run ? ok() : no('old'), still ? 0 : ms));
const add = (s, html) => { s.insertAdjacentHTML('beforeend', html); return s.lastElementChild; };
const at = async (s, el, me) => {
  const p = s.querySelector('.ptr,.dot'), a = s.getBoundingClientRect(), b = el.getBoundingClientRect();
  p.style.left = (b.left + b.width / 2 - a.left) / a.width * 100 + '%'; p.style.top = (b.top + b.height / 2 - a.top) / a.height * 100 + '%';
  await wait(620, me); p.classList.remove('tap'); void p.getBoundingClientRect(); p.classList.add('tap'); await wait(200, me);
};
const type = async (el, text, me, ms = 38) => { for (const c of still ? [text] : text) { el.textContent += c; await wait(ms, me); } };
const speak = (s, text) => { s.querySelector('.say2')?.remove(); add(s, `<div class="say2">${text}</div>`); };
const allow = async (s, q, me) => {
  const box = add(s, `<div class="perm">${q}<div><i class="y">Yes</i><i>No</i></div></div>`); await wait(1300, me);
  words('Jarvis, yes'); await wait(700, me); box.querySelector('.y').classList.add('hit'); await wait(500, me); box.remove();
};
const words = t => { $('#words').textContent = t; };

const SCENES = {
  laptop: [
    ["Answer Meera's mail: Friday works", async me => {
      lap.innerHTML = desk(); const w = add(lap, `<div class="win mailw"><b>Mail</b><p class="from">Meera: Can we meet on Friday at 4?</p><p class="txt"></p><span class="sendb">Send</span></div>`);
      await wait(500, me); await at(lap, w.querySelector('.txt'), me); await type(w.querySelector('.txt'), 'Friday at 4 works for me. See you there!', me);
      const s = w.querySelector('.sendb'); await at(lap, s, me); await allow(lap, 'Send this to Meera?', me);
      s.textContent = 'Sent'; s.classList.add('done'); speak(lap, 'Sent to Meera.'); }],
    ['Work out 64 times 37', async me => {
      lap.innerHTML = desk(); const w = add(lap, `<div class="win calc"><b>Calculator</b><output></output><div class="keys">${[...'789÷456×123−0.=+'].map(k => `<i${k === '=' ? ' class="eq"' : ''}>${k}</i>`).join('')}</div></div>`), o = w.querySelector('output');
      await wait(400, me);
      for (const k of '64×37=') { const b = [...w.querySelectorAll('i')].find(i => i.textContent === k); await at(lap, b, me); b.classList.add('hit'); o.textContent = k === '=' ? '2,368' : o.textContent + k; await wait(120, me); b.classList.remove('hit'); }
      speak(lap, 'It shows 2,368.'); }],
    ['Save today\'s top 5 AI news on my desktop', async me => {
      lap.innerHTML = desk(); speak(lap, 'Looking for the news. You can go on working.'); await wait(2300, me);
      add(lap, '<div class="icon new" style="top:43%">AI news</div>'); speak(lap, 'Done. "AI news" is on your desktop.'); }],
  ],
  both: [
    ['On my phone, switch on battery saver', async me => {
      lap.innerHTML = desk(); pho.innerHTML = home(); speak(lap, 'On your phone: battery saver.'); await wait(700, me);
      await at(pho, pho.querySelector('.aim'), me);
      const a = add(pho, `<div class="app">${top_}<h5>Battery</h5><div class="row"><span>82% left<small>About 14 hours</small></span></div><div class="row"><span>Battery saver</span><span class="sw"></span></div><div class="row"><span>Battery use</span></div></div>`);
      pho.append(pho.querySelector('.dot')); await wait(500, me); const s = a.querySelector('.sw'); await at(pho, s, me); s.classList.add('on'); await wait(400, me); speak(lap, 'Battery saver is on.'); }],
    ["Text Dad that I'll be late", async me => { lap.innerHTML = desk(); speak(lap, 'Writing to Dad on your phone.'); await chat(lap, me); }],
  ],
  phone: [
    ["Text Dad that I'll be late", async me => chat(pho, me)],
    ['Switch on battery saver', async me => {
      pho.innerHTML = home(); await wait(400, me); await at(pho, pho.querySelector('.aim'), me);
      const a = add(pho, `<div class="app">${top_}<h5>Battery</h5><div class="row"><span>82% left<small>About 14 hours</small></span></div><div class="row"><span>Battery saver</span><span class="sw"></span></div><div class="row"><span>Battery use</span></div></div>`);
      pho.append(pho.querySelector('.dot')); await wait(500, me); const s = a.querySelector('.sw'); await at(pho, s, me); s.classList.add('on'); }],
  ],
  remote: [
    ['Is my download finished?', async me => {
      lap.innerHTML = desk(); const w = add(lap, `<div class="win mailw"><b>Downloads</b><p class="from">holiday-video.mp4</p><p class="txt">100%, finished at 4:02</p></div>`), a = far(); await wait(500, me);
      tell(a, 'Is my download finished?', true); await wait(900, me); await at(lap, w.querySelector('.txt'), me); await wait(400, me); tell(a, 'Yes, it finished at 4:02.'); }],
    ['Send Meera the report on my desktop', async me => {
      lap.innerHTML = desk('<div class="icon new" style="top:43%">Report</div>'); const a = far(); await wait(500, me); tell(a, 'Send Meera the report on my desktop', true); await wait(700, me);
      const w = add(lap, `<div class="win mailw"><b>Mail to Meera</b><p class="from">Report.pdf</p><p class="txt"></p><span class="sendb">Send</span></div>`); await wait(400, me); await at(lap, w.querySelector('.txt'), me); await type(w.querySelector('.txt'), 'Hi Meera, here is the report.', me);
      const s = w.querySelector('.sendb'); await allow(pho, 'Send this to Meera?', me); await at(lap, s, me); s.textContent = 'Sent'; s.classList.add('done'); tell(a, 'Sent to Meera.'); }],
  ],
};
const far = () => { pho.innerHTML = `<div class="app">${top_}<h5>My laptop</h5></div>`; return pho.querySelector('.app'); };
const tell = (a, text, mine) => add(a, `<p class="msg${mine ? ' me' : ''}">${text}</p>`);
async function chat(ask, me) {
  pho.innerHTML = home(); await wait(500, me); await at(pho, pho.querySelector('.aim'), me);
  const a = add(pho, `<div class="app">${top_}<h5>Dad</h5><p class="msg">When will you be home?</p><div class="typ"><p></p><i></i></div></div>`); pho.append(pho.querySelector('.dot'));
  await wait(500, me); const t = a.querySelector('.typ p'); await at(pho, t, me); await type(t, "I'll be late today", me, 45);
  await at(pho, a.querySelector('.typ i'), me); await allow(ask, 'Send this to Dad?', me);
  t.textContent = ''; a.querySelector('.msg').insertAdjacentHTML('afterend', '<p class="msg me">I\'ll be late today</p>'); if (ask === lap) speak(lap, 'Sent to Dad.');
}


// The first screen tells the four stories, one after the other. Whoever taps one stays with it.
const WAYS = [['laptop', 'Laptop'], ['both', 'Phone, from the laptop'], ['phone', 'Phone on its own'], ['remote', 'Laptop, from the phone']];
let turn = 0, chosen = null, seen = true;
const next = [0, 0, 0, 0];
async function play(w) {
  const me = ++run, [mode] = WAYS[w], list = SCENES[mode], [say, act] = list[next[w]++ % list.length], said = $('#said'), hero = $('.hero');
  turn = w; body.dataset.mode = mode;
  $$('#tries button').forEach((b, i) => b.setAttribute('aria-pressed', i === w));
  const hearing = on => { said.classList.toggle('hearing', on); hero.classList.toggle('talk', on); };
  try {
    lap.innerHTML = desk(); pho.innerHTML = home(); hearing(true); words('');
    await type($('#words'), 'Jarvis, ' + (/^(On|Text|Work|Save|Switch|Answer|Is|Send)/.test(say) ? say[0].toLowerCase() + say.slice(1) : say), me, 34);
    await wait(450, me); hearing(false); await act(me); await wait(3400, me);
    if (!still && seen && !document.hidden) play(chosen ?? (w + 1) % WAYS.length);
  } catch (e) { if (e !== 'old') throw e; }
}
$('#tries').innerHTML = WAYS.map(([, name]) => `<button aria-pressed="false">${name}</button>`).join('');
$('#tries').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { chosen = [...b.parentNode.children].indexOf(b); play(chosen); } });
document.addEventListener('visibilitychange', () => { if (!document.hidden && seen) play(turn); });
new IntersectionObserver(([e]) => { const was = seen; seen = e.isIntersecting; if (seen && !was) play(turn); else if (!seen) run++; }).observe($('.stage'));
play(android ? 2 : 0);

// The right thing first for the device in front of it
if (android) for (const c of $$('.cta')) c.innerHTML = '<a class="btn" href="#phone">Get it for Android</a><a class="btn line2" href="#laptop">And for Windows</a>';
if (onPhone) $$('#laptop .setup .know').forEach(k => k.insertAdjacentHTML('beforebegin', '<button class="btn" id="share">Send this page to my laptop</button>'));
else $('#apk').innerHTML = `<span class="scan"><img src="qr.svg" alt="QR code that opens this page on a phone" width="124" height="124"><span>Point the phone's camera here: this page opens there, with the download. ${$('#apk').innerHTML.replace('class="btn"', '').replace('Download for Android', 'Or get the file here')}</span></span>`;
$('#share')?.addEventListener('click', async e => {
  const url = location.href.split('#')[0] + '#laptop';
  try { await navigator.share({ title: 'noca-voice', url }); } catch (x) { if (x.name !== 'AbortError') { await navigator.clipboard?.writeText(url); e.target.textContent = 'Link copied'; } }
});

// The newest version of the app stands in phone.json, which the app itself reads, too
fetch('phone.json').then(r => r.json()).then(j => {
  if (!j.url.startsWith('https://github.com/rishu-tgbmrk11-boop/noca-voice/releases/download/')) return;
  $$('[data-apk]').forEach(a => a.href = j.url); $$('[data-version]').forEach(v => v.textContent = j.name);
}).catch(() => {});

$$('.copy').forEach(b => b.addEventListener('click', async () => {
  const code = b.previousElementSibling;
  try { await navigator.clipboard.writeText(code.textContent); b.textContent = 'Copied'; } catch { getSelection().selectAllChildren(code); b.textContent = 'Press Ctrl+C'; }
  setTimeout(() => b.textContent = 'Copy', 2500);
}));
const links = $('#links'), menu = $('#menu'), open = on => { links.classList.toggle('open', on); menu.setAttribute('aria-expanded', on); };
menu.addEventListener('click', () => open(!links.classList.contains('open')));
links.addEventListener('click', () => open(false));
document.addEventListener('keydown', e => { if (e.key === 'Escape' && links.classList.contains('open')) { open(false); menu.focus(); } });
// On a small screen the long parts are folded up. A link to one of them opens it
if (matchMedia('(max-width:700px)').matches) $$('.fold').forEach(d => d.open = false);
const unfold = () => { if (!/^#[\w-]+$/.test(location.hash)) return; const d = $(location.hash); if (d) (d.matches('details') ? d : d.querySelector('.fold') || d).open = true; };
addEventListener('hashchange', unfold); unfold();
const answer = (t, id) => { $('#after').textContent = t; $('#yes').classList.toggle('hit', id === 'yes'); $('#no').classList.toggle('hit', id === 'no'); };
$('#yes').onclick = () => answer('Sent, once. The next mail needs a new yes.', 'yes');
$('#no').onclick = () => answer('Not sent. It stays as a draft.', 'no');
}
