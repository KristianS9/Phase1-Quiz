// How-to guide: first-visit prompt, five-step guide, landing-page tile.
// Loaded after script.js, and uses its applyTheme, applyFontSize, fisherYates and allAttempts.
const GUIDE_KEY = 'p1quiz_guide_seen';
const ARROW = '<svg viewBox="0 0 26 14" aria-hidden="true"><path d="M2 7h21M17 2l6 5-6 5"/></svg>';

function guideSeen() { try { return !!localStorage.getItem(GUIDE_KEY); } catch (e) { return true; } }
function markGuideSeen() { try { localStorage.setItem(GUIDE_KEY, '1'); } catch (e) {} }

const guide = { step: 0, answer: null, sim: null, returnTo: null };

// ── Step 1: appearance ──
const GUIDE_THEMES = [
  ['midnight', 'Midnight', 'Dark, warm', '#070c16', '#e8dec5', '#c98758'],
  ['lab', 'Lab', 'Dark, clinical', '#0b1016', '#e6ecf2', '#7fe3d0'],
  ['vellum', 'Vellum', 'Light, paper', '#efe5cb', '#1a1410', '#8a4f2c'],
];
function currentTheme() {
  return document.body.classList.contains('vellum-mode') ? 'vellum' : document.body.classList.contains('lab-mode') ? 'lab' : 'midnight';
}
function currentSize() {
  return document.body.classList.contains('font-xl') ? 'xl' : document.body.classList.contains('font-lg') ? 'large' : 'normal';
}
function themePicture(bg, ink, accent) {
  const row = (y, w, c, o) => `<rect x="22" y="${y}" width="${w}" height="5" rx="2" fill="${c}" opacity="${o}"/>`;
  return `<svg viewBox="0 0 180 92" aria-hidden="true"><rect width="180" height="92" fill="${bg}"/>
    <path d="M10 22V10h12M170 70v12h-12" fill="none" stroke="${accent}" stroke-width="2"/>
    ${row(18, 126, ink, 1)}${row(29, 84, ink, 1)}
    <rect x="22" y="45" width="136" height="13" fill="none" stroke="${accent}"/><rect x="22" y="63" width="136" height="13" fill="none" stroke="${ink}" opacity=".3"/>
    <rect x="28" y="49" width="70" height="5" rx="2" fill="${accent}"/><rect x="28" y="67" width="52" height="5" rx="2" fill="${ink}" opacity=".5"/></svg>`;
}
function stepLook() {
  return `<div class="g-themes" role="group" aria-label="Theme">${GUIDE_THEMES.map(([id, name, note, bg, ink, ac]) =>
      `<button class="g-theme" data-act="theme" data-v="${id}" aria-pressed="${currentTheme() === id}">${themePicture(bg, ink, ac)}<b>${name}</b><i>${note}</i></button>`).join('')}</div>
    <div class="g-sizes" role="group" aria-label="Text size">Text size ${[['normal', 'A'], ['large', 'A+'], ['xl', 'A++']].map(([v, t]) =>
      `<button class="g-size" data-act="size" data-v="${v}" aria-pressed="${currentSize() === v}">${t}</button>`).join('')}</div>
    <div class="g-sample">Questions will look like this. Pick the size you can read comfortably.</div>`;
}

// ── Step 2: ways to revise ──
const GUIDE_ROUTES = [
  ['A block, such as Block 2', 'Which lectures, and in order or random', 'Questions from those lectures only'],
  ['All Questions', '10, 25, 50, 100 or your own number', 'A shuffled mix from every block'],
  ['Block 2 Equations', 'Study or practise', 'Calculations with new numbers each time'],
];
function stepRoutes() {
  return `<div class="g-routes"><div class="g-route head"><div>Tap this tile</div><i></i><div>Choose</div><i></i><div>You get</div></div>${GUIDE_ROUTES.map(([a, b, c]) =>
    `<div class="g-route"><div class="from">${a}</div>${ARROW}<div class="pick">${b}</div>${ARROW}<div class="get">${c}</div></div>`).join('')}</div>
    <p class="g-note">Want exam pressure? Turn on the question timer before you start. It counts up and turns from green to red at one minute.</p>
    <p class="g-note">Anatomy questions aren’t included yet, and formative questions that need an image have been left out.</p>`;
}

// ── Step 3: sample question ──
const GUIDE_OPTS = ['Right atrium', 'Right ventricle', 'Left atrium', 'Left ventricle', 'Coronary sinus'];
function stepAnswer() {
  const a = guide.answer, done = a !== null;
  return `<div class="g-q"><div class="q">Which part of the heart pumps blood into the aorta?</div>${GUIDE_OPTS.map((o, i) => {
      const cls = done && i === 3 ? 'right' : done && i === a ? 'wrong' : '';
      const tag = done && i === 3 ? 'Correct answer' : done && i === a ? 'Your answer' : '';
      return `<button class="g-opt ${cls}" data-act="answer" data-v="${i}" ${done ? 'disabled' : ''}><span>${'ABCDE'[i]}</span>${o}${tag ? `<em>${tag}</em>` : ''}</button>`;
    }).join('')}
    ${done ? `<div class="g-why" tabindex="-1"><b>${a === 3 ? 'Correct.' : 'Not this time.'}</b> The left ventricle ejects oxygenated blood through the aortic valve into the aorta.
      <ul><li>The explanation opens as soon as you answer, right or wrong.</li><li>Answers and explanations are pulled from Kristian’s Notion notes. If one came from somewhere else, the label underneath says so.</li><li>Your first answer counts, so you can’t change it.</li><li>On a keyboard, press 1–5 to answer and Space for the next question.</li><li>Think a question is wrong? Use “Report question” under it.</li></ul></div>` : ''}</div>`;
}

// ── Step 4: which questions come back. Same rule as sortPoolByRecency() ──
function newSim() {
  const s = { total: 10, right: new Set([2, 8]), missed: new Set([5]), round: [], marks: {}, settled: false, msg: '' };
  s.round = [5, 1, 4, 7]; s.marks = { 5: true, 1: true, 4: false, 7: true };
  s.msg = 'Mark each question right or wrong, then finish the round.';
  return s;
}
function simList(ns) { return ns.length > 1 ? ns.slice(0, -1).map(n => 'Q' + n).join(', ') + ' and Q' + ns.at(-1) : 'Q' + ns[0]; }
function simFinish(s) {
  const ok = s.round.filter(q => s.marks[q]), no = s.round.filter(q => !s.marks[q]);
  // As on the real site, a wrong answer does not remove a question already in the "right" list
  ok.forEach(q => { s.right.add(q); s.missed.delete(q); });
  no.forEach(q => { if (!s.right.has(q)) s.missed.add(q); });
  s.settled = true;
  const stay = no.filter(q => !s.right.has(q));
  s.msg = [ok.length ? `${simList(ok)} ${ok.length > 1 ? 'move' : 'moves'} to the back.` : '', stay.length ? `${simList(stay)} ${stay.length > 1 ? 'stay' : 'stays'} at the front because you missed ${stay.length > 1 ? 'them' : 'it'}.` : ''].join(' ');
}
function simNext(s) {
  const all = Array.from({ length: s.total }, (_, i) => i + 1);
  const front = fisherYates(all.filter(q => !s.right.has(q))), back = fisherYates(all.filter(q => s.right.has(q)));
  s.round = [...front, ...back].slice(0, 4);
  s.marks = Object.fromEntries(s.round.map(q => [q, true]));
  s.settled = false;
  s.msg = front.length >= 4 ? 'The new round comes from the front of the queue.'
    : front.length ? 'The front ran out, so the round is topped up from the back.' : 'You’ve got them all right, so they start coming round again.';
}
function stepQueue() {
  const s = guide.sim || (guide.sim = newSim());
  const inRound = q => !s.settled && s.round.includes(q);
  const all = Array.from({ length: s.total }, (_, i) => i + 1).filter(q => !inRound(q));
  const chip = q => `<span class="g-chip ${s.right.has(q) ? 'ok' : s.missed.has(q) ? 'missed' : ''}" data-q="${q}">Q${q}${s.right.has(q) ? ' ✓' : s.missed.has(q) ? ' ✗' : ''}</span>`;
  const front = all.filter(q => !s.right.has(q)).map(chip).join(''), back = all.filter(q => s.right.has(q)).map(chip).join('');
  return `${s.settled ? '' : `<div class="g-lane round"><h3>Your round</h3><div class="g-round">${s.round.map(q =>
      `<div class="g-ask" data-q="${q}"><b>Q${q}</b><div><button class="r" data-act="mark" data-v="${q}:1" aria-pressed="${s.marks[q]}" aria-label="Q${q} right">✓</button><button class="w" data-act="mark" data-v="${q}:0" aria-pressed="${!s.marks[q]}" aria-label="Q${q} wrong">✗</button></div></div>`).join('')}</div></div>`}
    <div class="g-lane"><h3>Front of the queue <span>new and missed questions</span></h3><div class="g-chips">${front}</div></div>
    <div class="g-lane rest"><h3>Back of the queue <span>questions you got right</span></h3><div class="g-chips">${back}</div></div>
    <div class="g-simbar"><p aria-live="polite">${s.msg}</p><button class="g-btn" data-act="${s.settled ? 'next-round' : 'finish-round'}">${s.settled ? 'Start next round' : 'Finish round'}</button></div>
    <p class="g-note">This happens in random modes only. The quiz remembers your last 300 correct answers, and older ones count as new again. There’s no daily schedule, so revise whenever suits you.</p>`;
}

// ── Step 5: saving ──
function stepSaving() {
  return `<div class="g-flow"><div><b>Exit part way</b>Your answers are kept.</div>${ARROW}<div><b>Resume tile</b>Carry on from the home screen.</div>${ARROW}<div><b>Finish</b>See marks lost by lecture, so you know what to revise.</div></div>
    <div class="g-devs"><figure><svg viewBox="0 0 84 66" aria-hidden="true"><rect x="12" y="6" width="60" height="42" rx="3"/><path d="M3 55h78l-4 6H7z"/><rect class="fill" x="21" y="30" width="9" height="11"/><rect class="fill" x="36" y="22" width="9" height="19"/><rect class="fill" x="51" y="15" width="9" height="26"/></svg>
      <figcaption><b>This browser</b>Holds your scores, unfinished quiz, theme and text size.</figcaption></figure>
      <figure><svg viewBox="0 0 84 66" aria-hidden="true"><rect x="26" y="3" width="32" height="60" rx="5"/><path d="M38 57h8"/><path d="M35 30h14" stroke-dasharray="3 3"/></svg>
      <figcaption><b>Another device</b>Starts empty. Scores don’t move between devices.</figcaption></figure></div>
    <p class="g-note">Clearing your browser data clears your scores too. Summary stats and Attempt history on the home screen show your progress over time.</p>`;
}

const GUIDE_STEPS = [
  ['Set it up how you like', 'Try a theme and a text size now. Both can be changed later, near the bottom of the home screen.', stepLook],
  ['Three ways to revise', 'Every quiz starts from a tile on the home screen.', stepRoutes],
  ['Answer, then read why', 'Try this one.', stepAnswer],
  ['Missed questions come back first', 'Questions you got right go to the back of the queue. Try it with ten questions.', stepQueue],
  ['Stop and pick up later', 'Block and All Questions quizzes save as you go.', stepSaving],
];

// ── Dialog ──
const guideOverlay = document.createElement('div');
guideOverlay.className = 'guide-overlay';
document.body.appendChild(guideOverlay);

function showGuideOverlay(html, label) {
  if (!guideOverlay.classList.contains('open')) guide.returnTo = document.activeElement;
  guideOverlay.innerHTML = html;
  guideOverlay.classList.add('open');
  document.body.classList.add('guide-open');
  document.querySelectorAll('.app, .topbar').forEach(el => { el.inert = true; });
  guideOverlay.firstElementChild.setAttribute('aria-label', label);
  guideOverlay.querySelector('h2').focus({ preventScroll: true });
}
function closeGuide() {
  markGuideSeen();
  guideOverlay.classList.remove('open');
  guideOverlay.innerHTML = '';
  document.body.classList.remove('guide-open');
  document.querySelectorAll('.app, .topbar').forEach(el => { el.inert = false; });
  refreshGuideTile();
  if (guide.returnTo && guide.returnTo.isConnected) guide.returnTo.focus({ preventScroll: true });
}
function openGuide() {
  markGuideSeen();
  Object.assign(guide, { step: 0, answer: null, sim: null });
  renderGuide(true);
}
function renderGuide(newStep) {
  const [title, intro, body] = GUIDE_STEPS[guide.step], last = guide.step === GUIDE_STEPS.length - 1;
  const old = {}, scroll = guideOverlay.querySelector('.g-body')?.scrollTop || 0;
  const active = document.activeElement, focus = active?.dataset?.act && [active.dataset.act, active.dataset.v];
  if (!newStep) guideOverlay.querySelectorAll('[data-q]').forEach(el => { old[el.dataset.q] = el.getBoundingClientRect(); });
  const html = `<div class="g-head"><div class="g-steps">${GUIDE_STEPS.map(([t], i) =>
      `<button data-act="go" data-v="${i}" class="${i === guide.step ? 'on' : i < guide.step ? 'done' : ''}" aria-label="Step ${i + 1}: ${t}" ${i === guide.step ? 'aria-current="step"' : ''}></button>`).join('')}</div>
      <button class="g-close" data-act="close">Skip to the quiz</button></div>
    <div class="g-body"><h2 tabindex="-1">${title}</h2><p>${intro}</p><div class="g-fig">${body()}</div></div>
    <div class="g-foot"><button class="g-btn" data-act="back" ${guide.step ? '' : 'disabled'}>Back</button><span>${guide.step + 1} of ${GUIDE_STEPS.length}</span>
      <button class="g-btn primary" data-act="${last ? 'close' : 'forward'}">${last ? 'Go to the quiz' : 'Next'}</button></div>`;
  if (newStep) { showGuideOverlay(`<div class="guide-card steps" role="dialog" aria-modal="true">${html}</div>`, 'How to use this quiz'); return; }
  guideOverlay.firstElementChild.innerHTML = html;
  guideOverlay.querySelector('.g-body').scrollTop = scroll;
  const again = focus && [...guideOverlay.querySelectorAll('[data-act]')].find(el => el.dataset.act === focus[0] && el.dataset.v === focus[1] && !el.disabled);
  (again || guideOverlay.querySelector('.g-why, [data-act$="-round"]') || guideOverlay.querySelector('h2')).focus({ preventScroll: true });
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  guideOverlay.querySelectorAll('[data-q]').forEach(el => {
    const a = old[el.dataset.q], b = el.getBoundingClientRect();
    if (a && (a.left !== b.left || a.top !== b.top)) el.animate([{ transform: `translate(${a.left - b.left}px, ${a.top - b.top}px)` }, { transform: 'none' }], { duration: 450, easing: 'cubic-bezier(.2,.7,.2,1)' });
  });
}
function showGuideWelcome() {
  showGuideOverlay(`<div class="guide-card welcome" role="dialog" aria-modal="true"><h2 tabindex="-1">Welcome. Is this your first time here?</h2>
    <p>A short guide shows you how to set the theme and text size, choose what to revise, and see why some questions come back sooner.</p>
    <div class="g-actions"><button class="g-btn primary" data-act="open">Show me how it works</button><button class="g-btn" data-act="close">Skip to the quiz</button></div>
    <small>You can open the guide any time from the home screen.</small></div>`, 'Welcome');
}

guideOverlay.addEventListener('click', e => {
  const b = e.target.closest('[data-act]'); if (!b) return;
  const v = b.dataset.v, s = guide.sim;
  switch (b.dataset.act) {
    case 'open': return openGuide();
    case 'close': return closeGuide();
    case 'back': guide.step--; return renderGuide(true);
    case 'forward': guide.step++; return renderGuide(true);
    case 'go': guide.step = +v; return renderGuide(true);
    case 'theme': applyTheme(v); break;
    case 'size': applyFontSize(v); break;
    case 'answer': guide.answer = +v; break;
    case 'mark': { const [q, ok] = v.split(':'); s.marks[q] = ok === '1'; break; }
    case 'finish-round': simFinish(s); break;
    case 'next-round': simNext(s); break;
  }
  renderGuide(false);
});
document.addEventListener('keydown', e => {
  if (!guideOverlay.classList.contains('open')) return;
  if (e.key === 'Escape') return closeGuide();
  if (e.key !== 'Tab') return;
  const f = [...guideOverlay.querySelectorAll('button:enabled')], first = f[0], last = f.at(-1);
  if (e.shiftKey && (document.activeElement === first || document.activeElement.tabIndex < 0)) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
});

// ── Landing-page tile and first-visit check ──
const guideTile = document.createElement('button');
guideTile.className = 'guide-tile';
guideTile.onclick = openGuide;
document.getElementById('resumeTile').before(guideTile);
function refreshGuideTile() {
  guideTile.innerHTML = `<span><b>How to use this quiz</b>${guideSeen() ? '' : '<mark>New</mark>'}<span>Themes, text size, ways to revise, and which questions come back</span></span>${ARROW}`;
}
// Called by submitGate() in script.js, right after the email step, which a browser only ever sees once.
// It is not called on page load, so the prompt can't appear on a return visit.
function offerGuide() {
  if (guideSeen() || allAttempts.length) return;
  markGuideSeen(); // counts as seen once shown, even if the tab is closed without choosing
  refreshGuideTile();
  showGuideWelcome();
}
refreshGuideTile();
