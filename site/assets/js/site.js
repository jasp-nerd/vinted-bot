// vinted-bot landing site: menus, tabs, copy buttons, the two sliders, and the small films that
// show what the app does. No dependencies. Everything on the page can be read without it.
(() => {
  'use strict';

  const root = document.documentElement;
  const $ = (sel, el = document) => el.querySelector(sel);
  const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
  const words = JSON.parse($('#words').textContent);
  const moves = root.classList.contains('mo');
  const resting = (el) => el.hasAttribute('data-offscreen') || document.hidden || el.matches(':hover, :focus-within');

  /* ───────── Theme (chosen in the footer, set in <head>) ───────── */
  const themeButtons = $$('[data-theme-set]');
  const showTheme = () => themeButtons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.themeSet === root.dataset.theme)));
  themeButtons.forEach((b) => b.addEventListener('click', () => { window.setTheme(b.dataset.themeSet); showTheme(); }));
  showTheme();

  /* ───────── Menus close on a click elsewhere, a choice or Escape ───────── */
  const menus = $$('[data-menu]');
  document.addEventListener('click', (e) => {
    for (const m of menus) if (m.open && (!m.contains(e.target) || e.target.closest('.menu__pop a'))) m.open = false;
  });
  document.addEventListener('keydown', (e) => {
    const m = e.key === 'Escape' && menus.find((x) => x.open);
    if (m) { m.open = false; $('summary', m).focus(); }
  });

  /* ───────── Loops rest while they're off-screen ───────── */
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) e.target.toggleAttribute('data-offscreen', !e.isIntersecting);
  }, { threshold: 0.2 });
  $$('[data-loop]').forEach((el) => { el.setAttribute('data-offscreen', ''); seen.observe(el); });

  /* ───────── Tabs (WAI-ARIA pattern). `selected` tells the part around them. ───────── */
  function select(tab, focus) {
    for (const t of $$('[role="tab"]', tab.closest('[role="tablist"]'))) {
      t.setAttribute('aria-selected', String(t === tab));
      t.tabIndex = t === tab ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = t !== tab;
    }
    if (focus) tab.focus();
    tab.dispatchEvent(new CustomEvent('selected', { bubbles: true }));
  }
  for (const list of $$('[role="tablist"]')) {
    const tabs = $$('[role="tab"]', list);
    const picked = (tab, focus) => { list.closest('[data-loop]')?.setAttribute('data-stopped', ''); select(tab, focus); };
    tabs.forEach((tab) => tab.addEventListener('click', () => picked(tab, false)));
    list.addEventListener('keydown', (e) => {
      const i = tabs.indexOf(document.activeElement);
      const to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: -1 }[e.key];
      if (i < 0 || to === undefined) return;
      e.preventDefault();
      picked(tabs.at(to % tabs.length), true);
    });
  }

  /* ───────── Copy buttons. data-copy: an element, a Markdown file, or (empty) the code beside it ───────── */
  const live = Object.assign(document.createElement('p'), { className: 'sr-only' });
  live.setAttribute('role', 'status');
  document.body.append(live);
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-copy]');
    if (!b) return;
    const from = b.dataset.copy;
    const label = $('[data-label]', b);
    b.before_ ??= label.textContent;
    let ok = true;
    try {
      const text = from.startsWith('/') ? await (await fetch(from)).text() : (from ? $(from) : $('pre', b.parentElement)).textContent.trim();
      await navigator.clipboard.writeText(text);
    } catch { ok = false; }
    b.classList.toggle('is-copied', ok);
    label.textContent = ok ? words.copied : words.copy_fail;
    live.textContent = ok ? words.copied_sr : words.copy_fail_sr;
    clearTimeout(b.timer_);
    b.timer_ = setTimeout(() => { b.classList.remove('is-copied'); label.textContent = b.before_; }, 2000);
  });

  /* ───────── Which computer is this? ───────── */
  const ua = navigator.userAgent;
  const phone = /iPhone|iPad|Android/i.test(ua) || (/Mac/.test(ua) && navigator.maxTouchPoints > 1);
  const os = phone ? null : /Win/i.test(ua) ? 'windows' : /Mac/i.test(ua) ? 'mac' : /Linux|X11|CrOS/i.test(ua) ? 'linux' : null;
  const osName = { windows: 'Windows', mac: 'Mac', linux: 'Linux' }[os];

  // The buttons name it. A phone can't run the app, so there they pass the link on instead.
  for (const b of $$('[data-get]')) {
    const label = $('[data-get-label]', b);
    if (osName) label.textContent = words.get_for.replace('{os}', osName);
    if (!phone) continue;
    label.textContent = words.send;
    b.addEventListener('click', async (e) => {
      e.preventDefault();
      const url = new URL('install/', $('.brand').href).href;
      try {
        if (navigator.share) await navigator.share({ title: 'vinted-bot', url });
        else { await navigator.clipboard.writeText(url); label.textContent = words.sent; live.textContent = words.sent; }
      } catch { /* closed the share sheet */ }
    });
  }
  if (phone) $$('[data-send]').forEach((el) => { el.hidden = false; });
  if (phone) $$('[data-desktop]').forEach((el) => { el.hidden = true; });

  /* ───────── An AI opens with the instructions filled in. Nothing says whether it did, so they
     are on the clipboard too, and the page says so. "Copy prompt" then copies that AI's version:
     a coding agent does the work, a chat explains it. ───────── */
  const copyPrompt = $('[data-copy="#agent-prompt"]');
  if (phone && copyPrompt) copyPrompt.dataset.copy = '#chat-prompt';
  document.addEventListener('click', async (e) => {
    const link = e.target.closest('[data-ai]');
    if (!link) return;
    const { ai, prompt } = link.dataset;
    copyPrompt.dataset.copy = prompt;
    try { await navigator.clipboard.writeText($(prompt).textContent.trim()); } catch { return; }
    const note = $('[data-opened]', link.closest('.sec'));
    note.textContent = note.dataset.text.replace('{app}', ai);
    note.hidden = false;
    note.scrollIntoView({ block: 'nearest' });
    live.textContent = note.textContent;
  });

  /* ───────── Films: lines that appear one after another, again every few seconds ───────── */
  function film(el, seconds) {
    if (!moves) return () => {};
    const loop = el.closest('[data-loop]');
    const play = () => { el.classList.remove('film-run'); void el.offsetWidth; el.classList.add('film-run'); };
    let since = seconds;
    setInterval(() => {
      if (loop.hasAttribute('data-offscreen') || document.hidden) return;
      if (since >= seconds) { since = 0; play(); } else if (!resting(loop)) since += 1;
    }, 1000);
    return () => { since = 0; play(); };
  }
  $$('.chat__body').forEach((el) => film(el, 11));

  /* ───────── Installer: opens on your computer, and the film follows the tab ───────── */
  const installer = $('[data-installer]');
  if (installer) {
    installer.addEventListener('selected', film(installer, 10));
    const tab = (name) => /^[a-z]+$/.test(name || '') && $(`[data-os="${name}"]`, installer);
    const mine = tab(os);
    const fromLink = () => tab(location.hash.slice(1));
    const first = fromLink() || mine;
    if (first) select(first);
    window.addEventListener('hashchange', () => { const t = fromLink(); if (t) select(t); });
  }

  /* ───────── Tabs that move on by themselves: the bar filling up is the clock ───────── */
  for (const el of $$('[data-tabs-auto]')) {
    const tabs = $$('[role="tab"]', el);
    tabs.forEach((tab, i) => tab.addEventListener('animationend', () => {
      if (!el.hasAttribute('data-stopped')) select(tabs[(i + 1) % tabs.length]);
    }));
  }

  /* ───────── Hero: types a search, and what it finds comes in ───────── */
  const finder = $('[data-finder]');
  if (finder) {
    const tabs = $$('[role="tab"]', finder);
    const query = $('[data-query]', finder);
    const panelOf = (tab) => document.getElementById(tab.getAttribute('aria-controls'));
    finder.addEventListener('selected', (e) => {
      const panel = panelOf(e.target);
      panel.classList.remove('streaming');
      void panel.offsetWidth;
      panel.classList.add('streaming');
      if (finder.hasAttribute('data-stopped')) { query.textContent = e.target.dataset.q; query.classList.remove('js-typing'); }
    });
    if (moves) {
      let current = 0;
      let hold = 90;      // ticks of 40 ms to rest on a finished search
      let erasing = true;
      const timer = setInterval(() => {
        if (finder.hasAttribute('data-stopped')) { clearInterval(timer); return; }
        if (resting(finder)) return;
        if (hold > 0) { hold -= 1; return; }
        const now = query.textContent;
        query.classList.add('js-typing');
        if (erasing) {
          if (now) { query.textContent = now.slice(0, -1); return; }
          current = (current + 1) % tabs.length;
          erasing = false;
          return;
        }
        const text = tabs[current].dataset.q;
        query.textContent = text.slice(0, now.length + 1);
        if (now.length + 1 < text.length) return;
        erasing = true;
        hold = 110;
        query.classList.remove('js-typing');
        select(tabs[current]);
      }, 40);
    }
  }

  /* ───────── Logo grid: the headline names the logo that's lit ───────── */
  for (const el of $$('[data-swap]')) {
    const names = $$('.swap__words span', el);
    const cells = $$('.swap__grid li', el);
    let on = 0;
    const show = (i) => {
      on = i;
      names.forEach((n, k) => { n.classList.toggle('on', k === i); n.toggleAttribute('aria-hidden', k !== i); });
      cells.forEach((c, k) => c.classList.toggle('on', k === i));
    };
    cells.forEach((c, i) => c.addEventListener('pointerenter', () => show(i)));
    if (moves) setInterval(() => { if (!resting(el)) show((on + 1) % names.length); }, 2500);
  }

  /* ───────── Sliders ───────── */
  const euros = (n, digits) => new Intl.NumberFormat(root.lang === 'en' ? 'en-GB' : root.lang, { style: 'currency', currency: 'EUR', minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);
  function slider(input, show) {
    const update = () => {
      const { min, max, value } = input;
      input.style.setProperty('--fill', `${((value - min) / (max - min)) * 100}%`);
      show(Number(value));
    };
    input.addEventListener('input', update);
    update();
  }
  const bill = $('[data-bill]');
  if (bill) slider($('input', bill), (price) => {
    const fee = 0.7 + price * 0.05;   // Vinted's buyer protection: €0.70 plus 5%
    $('[data-price]', bill).textContent = euros(price, 2);
    $('[data-fee]', bill).textContent = euros(fee, 2);
    $('[data-pay]', bill).textContent = euros(price + fee, 2);
  });

  /* ───────── Guides: the contents list follows along ───────── */
  const toc = $('[data-toc]');
  if (toc) {
    const links = $$('a', toc);
    const heads = links.map((a) => document.getElementById(decodeURIComponent(a.hash.slice(1))));
    const follow = () => {
      const past = heads.filter((h) => h.getBoundingClientRect().top < 140).length;
      links.forEach((a, i) => a.classList.toggle('on', i === Math.max(0, past - 1)));
    };
    window.addEventListener('scroll', follow, { passive: true });
    follow();
  }
})();
