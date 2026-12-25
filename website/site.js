{
const $ = s => document.querySelector(s), body = document.body, lap = $('#lap'), pho = $('#pho');
const REPO = 'https://github.com/rishu-tgbmrk11-boop/noca-voice';
const LINE = 'irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/install.ps1 | iex';
const still = matchMedia('(prefers-reduced-motion: reduce)').matches, android = /Android/i.test(navigator.userAgent), onPhone = android || /iPhone|iPad/i.test(navigator.userAgent);
const APK = REPO + '/releases/download/phone-v0.7/noca-voice.apk';       // phone.json knows the newest one, see below

const COPY = `<div class="line"><code id="line">${LINE}</code><button id="copy">Copy</button></div>`;
const MODES = {
  laptop: { title: 'Say it, and your laptop does it.', offer: onPhone
    ? `<p>This version is for a Windows 11 laptop, so open this page there to install it.</p><button class="btn" id="share">Send the link to my laptop</button>`
    : `${COPY}<ol><li>Open <kbd>PowerShell</kbd> from the Start menu.</li><li>Paste the line and press <kbd>Enter</kbd>. It shows what it will do and asks first.</li><li>When it is ready, say "Jarvis, wake up".</li></ol>` },
  both: { title: 'Tell your laptop, and your phone does it.', offer: onPhone
    ? `<p>Here your laptop does the work, so open this page there to install it. Then it shows a code, and this phone scans it.</p><button class="btn" id="share">Send the link to my laptop</button>`
    : `${COPY}<ol><li>Run this line in <kbd>PowerShell</kbd>, also if you have the laptop version already: it updates it.</li><li>Say "Jarvis, wake up", then "connect my phone".</li><li>On the phone, open Developer options, Wireless debugging, "Pair device with QR code", and scan the code on the laptop.</li></ol><p class="note">For Android 11 or newer. Older phones need a cable. <a href="${REPO}#your-android-phone-too">All steps</a></p>` },
  phone: { title: 'Say it, and your phone does it.', offer: android
    ? `<a class="btn" data-apk href="${APK}">Download for Android</a><ol><li>Open the file and allow the install.</li><li>Choose an AI and paste its key. A free one is enough to start.</li><li>Switch noca-voice on, as the app shows you. Then tap its button and speak.</li></ol><p class="note">Version <span data-version>0.7</span>, for Android 9 or newer. <a href="#blocked">Is the install blocked?</a></p>`
    : onPhone ? `<p>This app needs an Android phone. Apple does not let one app use other apps.</p>`
    : `<div class="scan"><img src="qr.svg" alt="QR code that opens this page on a phone" width="164" height="164"><div><p><b>Point your Android phone's camera here.</b> This page opens on the phone, and you install the app there.</p><p class="note">Version <span data-version>0.7</span>, for Android 9 or newer. <a data-apk href="${APK}">Or get the file here</a>.</p></div></div>` },
  remote: { title: 'Say it to your phone, and your laptop does it.', offer: onPhone
    ? android
      ? `<a class="btn" data-apk href="${APK}">Download for Android</a><ol><li>Install the app. For this alone, it needs no AI key.</li><li>On your Windows laptop, open this page and install the laptop version.</li><li>There, say "Jarvis, let my phone control this laptop", and point the camera of this phone at the code.</li></ol><p class="note">Version <span data-version>0.7</span>. <a href="#blocked">Is the install blocked?</a></p>`
      : `<p>This needs an Android phone and a Windows 11 laptop.</p>`
    : `${COPY}<ol><li>Run this line in <kbd>PowerShell</kbd>, also if you have the laptop version already: it updates it.</li><li>Get the <a href="#phone" data-go="phone">Android app</a> on your phone, version 0.7 or newer.</li><li>Say "Jarvis, let my phone control this laptop", point the camera of the phone at the code, and compare the six digits.</li></ol><p class="note">Then open My laptop in the app. <a href="${REPO}#this-laptop-from-your-phone">All steps</a></p>` },
};
const SAY = [
  ['"Answer Meera\'s mail: Friday works"', 'Writes the reply, reads it to you, and sends it after your yes.'],
  ['"Find today\'s top 5 AI news and save it on my desktop"', 'Searches the web and writes the file, without opening a window.'],
  ['"While I work, fill in this form"', 'Does it behind your own window. Your mouse and keyboard stay yours.'],
  ['"Make it blue instead"', 'Changes the task it is doing, without starting over.'],
  ['"Save this as morning music"', 'From then on, "morning music" does the same steps at once, without the AI.'],
  ['"Where do I change the font? Show me"', 'Puts a box around it and explains. The click is yours.'],
  ['"Never look at my WhatsApp"', 'Paints that app black in every picture the AI gets.'],
  ['"Remind me at 5 to call Dad"', 'Says it at five, as long as the laptop is on.'],
  ['"Any messages on my phone?"', 'Tells you what came in. Login codes and money apps are left out.'],
  ['"Show my phone"', 'Opens your phone live in a window, for your mouse and keyboard.'],
  ['"On my laptop, pause the music"', 'Said to your phone, in any app. The laptop at home does it.'],
  ['"Is my download finished?"', 'Asked from the bus. The laptop looks, and the phone shows the answer.'],
];
$('#list').innerHTML = SAY.map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join('');

const PTR = '<svg class="ptr" viewBox="0 0 24 24"><path d="M4 2l15 11-7 1.2L8.6 21z"/></svg>', DOT = '<div class="dot"></div>';
const desk = (more = '') => `<div class="icon dir" style="top:4%">Biology</div><div class="icon dir" style="top:24%">Photos</div>${more}<div class="bar"><i></i><i></i><i></i><i></i></div>${PTR}`;
const top_ = '<div class="st"><span>4:05</span><span>82%</span></div>', home = () => `${top_}<div class="home">${'<i></i>'.repeat(10)}<i class="aim"></i><i></i></div>${DOT}`;
let run = 0, playing = 0;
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

async function play(n) {
  const me = ++run, mode = body.dataset.mode, list = SCENES[mode], [say, act] = list[n]; playing = n;
  document.querySelectorAll('#tries button').forEach((b, i) => b.setAttribute('aria-pressed', i === n));
  try {
    lap.innerHTML = desk(); pho.innerHTML = home(); $('#said').classList.add('hearing'); words('');
    await type($('#words'), 'Jarvis, ' + (/^(On|Text|Work|Save|Switch|Answer|Is|Send)/.test(say) ? say[0].toLowerCase() + say.slice(1) : say), me, 32);
    await wait(350, me); $('#said').classList.remove('hearing'); await act(me); await wait(3600, me); if (!still && !document.hidden) play((n + 1) % list.length);
  } catch (e) { if (e !== 'old') throw e; }
}
let app;
const newest = () => { if (app) { document.querySelectorAll('[data-apk]').forEach(a => a.href = app.url); document.querySelectorAll('[data-version]').forEach(v => v.textContent = app.name); } };
fetch('phone.json').then(r => r.json()).then(j => { if (j.url.startsWith(REPO + '/releases/download/')) { app = j; newest(); } }).catch(() => {});
function show(mode, focus) {
  body.dataset.mode = mode; $('#title').textContent = MODES[mode].title; $('#offer').innerHTML = MODES[mode].offer; $('#offer').setAttribute('aria-labelledby', 't-' + mode); newest();
  document.querySelectorAll('.pick button').forEach(b => { const on = b.dataset.to === mode; b.setAttribute('aria-selected', on); b.tabIndex = on ? 0 : -1; if (on && focus) b.focus(); });
  $('#tries').innerHTML = SCENES[mode].map(([s]) => `<button aria-pressed="false">${s}</button>`).join('');
  play(0);
}
$('.pick').addEventListener('click', e => { const b = e.target.closest('button'); if (b) show(b.dataset.to); });
$('.pick').addEventListener('keydown', e => { const k = Object.keys(MODES), i = k.indexOf(body.dataset.mode), d = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); show(k[(i + d + k.length) % k.length], true); } });
$('#tries').addEventListener('click', e => { const b = e.target.closest('button'); if (b) play([...b.parentNode.children].indexOf(b)); });
document.addEventListener('click', e => { const a = e.target.closest('[data-go]'); if (a) show(a.dataset.go); if (e.target.closest('[href="#blocked"]')) $('#blocked').open = true; });
document.addEventListener('visibilitychange', () => { if (!document.hidden) play(playing); });
$('#offer').addEventListener('click', async e => {
  const b = e.target;
  if (b.id === 'copy') { try { await navigator.clipboard.writeText(LINE); b.textContent = 'Copied'; } catch { getSelection().selectAllChildren($('#line')); b.textContent = 'Press Ctrl+C'; } setTimeout(() => { if (b.isConnected) b.textContent = 'Copy'; }, 2500); }
  if (b.id === 'share') { try { await navigator.share({ title: 'noca-voice', url: location.href.split('#')[0] }); } catch (x) { if (x.name !== 'AbortError') { await navigator.clipboard?.writeText(location.href.split('#')[0]); b.textContent = 'Link copied'; } } }
});
const answer = (t, id) => { $('#after').textContent = t; $('#yes').classList.toggle('hit', id === 'yes'); $('#no').classList.toggle('hit', id === 'no'); };
$('#yes').onclick = () => answer('Sent, once. The next mail needs a new yes.', 'yes');
$('#no').onclick = () => answer('Not sent. It stays as a draft.', 'no');
const want = { '#laptop': 'laptop', '#phone-from-laptop': 'both', '#phone': 'phone', '#laptop-from-phone': 'remote' }[location.hash];
if (android) { const b = $('footer .btn'); b.dataset.go = 'phone'; b.textContent = 'Get the Android app'; }
show(want || (android ? 'phone' : 'laptop'));
}
