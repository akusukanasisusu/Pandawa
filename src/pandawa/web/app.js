/* Pandawa dashboard. Plain JavaScript, no build step, no external requests.
   Every piece of user text goes in through textContent (see h() below), never innerHTML. */
(() => {
  'use strict';

  // ---------------------------------------------------------------- helpers
  const $ = (sel, root = document) => root.querySelector(sel);

  function append(el, kids) {
    for (const kid of kids.flat(Infinity)) {
      if (kid == null || kid === false) continue;
      el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    }
  }

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value == null || value === false) continue;
      if (key === 'class') el.className = value;
      else if (key === 'text') el.textContent = value;
      else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
      else if (key === 'list' || key === 'form' || key.includes('-')) el.setAttribute(key, value === true ? '' : value);
      else if (key in el) el[key] = value;
      else el.setAttribute(key, value === true ? '' : value);
    }
    append(el, kids);
    return el;
  }

  const PATHS = {
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    bag: '<path d="M5 8h14l-1 12H6z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>',
    wallet: '<path d="M4 7h15a1 1 0 0 1 1 1v11H5a1 1 0 0 1-1-1z"/><path d="M4 7l12-3v3"/><circle cx="16" cy="13.5" r="1.2"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    file: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>',
    edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
    trash: '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.5v.01"/>',
    copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
    download: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    spark: '<path d="M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1"/>',
    contrast: '<circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16z" fill="currentColor"/>',
  };

  function icon(name) {
    const tpl = document.createElement('template');
    tpl.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + PATHS[name] + '</svg>';
    return tpl.content.firstChild;
  }

  const todayISO = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  };
  const hhmm = (min) => `${String(Math.floor(((min % 1440) + 1440) % 1440 / 60)).padStart(2, '0')}:00`;
  const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
  const pct = (done, total) => (total ? Math.round((done / total) * 100) : 0);

  function toast(message, isError) {
    const el = h('div', { class: 'toast' + (isError ? ' error' : ''), text: message });
    $('#toasts').append(el);
    setTimeout(() => el.remove(), isError ? 5000 : 2600);
  }

  async function api(method, url, body) {
    const init = { method, headers: {} };
    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, init);
    } catch (err) {
      throw new Error('Can’t reach Pandawa. Is `pandawa serve` still running?');
    }
    const type = res.headers.get('Content-Type') || '';
    const data = type.includes('json') ? await res.json() : await res.text();
    if (!res.ok) throw new Error((data && data.error) || `Something went wrong (${res.status})`);
    return data;
  }

  // ------------------------------------------------------------------ state
  let state = null;
  const opts = { session: 'evening', prep: 90, travel: 0, wrap: 30 };
  const TABS = [
    ['schedule', 'Schedule', 'clock'],
    ['shots', 'Shots', 'camera'],
    ['gear', 'Gear', 'bag'],
    ['budget', 'Budget', 'wallet'],
    ['light', 'Light', 'sun'],
    ['export', 'Call sheet', 'file'],
  ];
  let tab = TABS.some((t) => t[0] === location.hash.slice(1)) ? location.hash.slice(1) : 'schedule';
  let shotFilter = 'all';
  let lightDate = null;
  let replacing = false;

  const query = () => new URLSearchParams(opts).toString();
  async function reload() {
    state = await api('GET', '/api/plan?' + query());
  }

  async function mutate(fn, message) {
    try {
      await fn();
      await reload();
      paintAll();
      if (message) toast(message);
    } catch (err) {
      toast(err.message, true);
      try { await reload(); paintAll(); } catch (_) { /* keep the error toast */ }
    }
  }

  // ---------------------------------------------------------------- theming
  function applyTheme(mode) {
    if (mode === 'light' || mode === 'dark') document.documentElement.dataset.theme = mode;
    else delete document.documentElement.dataset.theme;
  }
  function savedTheme() { try { return localStorage.getItem('pandawa-theme') || 'auto'; } catch (_) { return 'auto'; } }
  function cycleTheme() {
    const next = { auto: 'light', light: 'dark', dark: 'auto' }[savedTheme()];
    try { localStorage.setItem('pandawa-theme', next); } catch (_) { /* private mode */ }
    applyTheme(next);
    toast(`Theme: ${next}`);
  }

  // ----------------------------------------------------------------- dialog
  function dialog() {
    let dlg = $('#dlg');
    if (!dlg) { dlg = h('dialog', { id: 'dlg' }); document.body.append(dlg); }
    return dlg;
  }

  function fieldEl(f, value) {
    const id = 'f-' + f.name;
    let input;
    if (f.type === 'select') {
      input = h('select', { name: f.name, id }, f.options.map((o) => h('option', { value: o, text: f.labels ? f.labels[o] : o })));
      input.value = value ?? f.options[0];
    } else if (f.type === 'checkbox') {
      return h('label', { class: 'starter-check' }, h('input', { type: 'checkbox', name: f.name, checked: !!value }), f.label);
    } else {
      input = h('input', {
        type: f.type || 'text', name: f.name, id, value: value ?? '', placeholder: f.placeholder || '',
        required: !!f.required, min: f.min, max: f.max, step: f.step, list: f.datalist ? 'dl-' + f.name : null,
        autocomplete: 'off', inputMode: f.inputMode,
      });
    }
    return h('label', { class: 'field' + (f.wide ? ' wide' : '') },
      h('span', { text: f.label }), input,
      f.datalist ? h('datalist', { id: 'dl-' + f.name }, f.datalist.map((v) => h('option', { value: v }))) : null,
      f.hint ? h('small', { class: 'hint', text: f.hint }) : null);
  }

  function openForm({ title, intro, fields = [], values = {}, submitLabel = 'Save', onSubmit, danger, extra }) {
    const dlg = dialog();
    const error = h('p', { class: 'chip red', hidden: true });
    const main = fields.filter((f) => !f.advanced);
    const adv = fields.filter((f) => f.advanced);
    const form = h('form', { method: 'dialog' },
      h('h2', { text: title }),
      intro ? h('p', { class: 'hint', text: intro }) : null,
      main.length ? h('div', { class: 'form-grid' }, main.map((f) => fieldEl(f, values[f.name]))) : null,
      adv.length ? h('details', null, h('summary', { text: 'Advanced location settings' }), h('div', { class: 'form-grid' }, adv.map((f) => fieldEl(f, values[f.name])))) : null,
      error,
      h('div', { class: 'dialog-actions' },
        extra || null,
        h('button', { type: 'button', class: 'btn', text: 'Cancel', onclick: () => dlg.close() }),
        h('button', { type: 'submit', class: 'btn ' + (danger ? 'danger' : 'primary'), text: submitLabel })));
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const data = {};
      for (const f of fields) {
        const el = form.elements[f.name];
        data[f.name] = f.type === 'checkbox' ? el.checked : el.value;
      }
      try {
        await onSubmit(data);
        dlg.close();
      } catch (err) {
        error.textContent = err.message;
        error.hidden = false;
      }
    });
    dlg.replaceChildren(form);
    dlg.showModal();
    const first = form.querySelector('input:not([type=checkbox]), select');
    if (first) first.focus();
  }

  function confirmBox(title, message, label, onConfirm) {
    openForm({ title, intro: message, submitLabel: label, danger: true, onSubmit: onConfirm });
  }

  // ---------------------------------------------------------- shared pieces
  function checkbox(checked, label, onchange) {
    return h('label', { class: 'check', title: label },
      h('input', { type: 'checkbox', checked, 'aria-label': label, onchange: (ev) => onchange(ev.target.checked) }),
      h('i', null, icon('check')));
  }

  function iconBtn(name, label, onclick, extraClass) {
    return h('button', { type: 'button', class: 'btn ghost icon small ' + (extraClass || ''), 'aria-label': label, title: label, onclick }, icon(name));
  }

  function emptyState(title, text, action) {
    return h('div', { class: 'empty card' }, icon('spark'), h('h3', { text: title }), h('p', { text }), action ? h('div', { style: 'margin-top:.8rem' }, action) : null);
  }

  const LIGHT_LABEL = { any: 'Any light', golden: 'Golden hour', blue: 'Blue hour' };
  function lightChip(light) {
    return h('span', { class: 'chip ' + (light === 'any' ? '' : light), text: LIGHT_LABEL[light] || light });
  }

  // ---------------------------------------------------------------- welcome
  function renderWelcome(cities) {
    const app = $('#app');
    const field = (label, input, hint) => h('label', { class: 'field' }, h('span', { text: label }), input, hint ? h('small', { class: 'hint', text: hint }) : null);
    const error = h('p', { class: 'chip red', hidden: true });
    const form = h('form', { class: 'card', autocomplete: 'off' },
      h('div', { class: 'form-grid' },
        h('div', { class: 'wide' }, field('Name your shoot', h('input', { type: 'text', name: 'name', required: true, placeholder: 'Debut cosplay shoot' }))),
        field('Shoot date', h('input', { type: 'date', name: 'date', value: todayISO(), required: true })),
        field('Location', h('input', { type: 'text', name: 'location', value: 'Jakarta', list: 'cities', required: true }), 'Pick a known city for automatic sun times.'),
        field('Character or concept', h('input', { type: 'text', name: 'character', placeholder: 'Who are you cosplaying?' })),
        field('Budget', h('input', { type: 'text', name: 'budget', placeholder: '1.5jt, 800k or 2500000', inputMode: 'text' }), 'Shortcuts like 300k and 1.5jt work.')),
      h('datalist', { id: 'cities' }, (cities || []).map((c) => h('option', { value: c }))),
      h('label', { class: 'starter-check', style: 'margin-top:.9rem' }, h('input', { type: 'checkbox', name: 'starter', checked: true }), 'Start with a beginner shot list and gear checklist'),
      error,
      h('div', { class: 'dialog-actions', style: 'margin-top:1rem' },
        replacing ? h('button', { type: 'button', class: 'btn', text: 'Keep my current plan', onclick: async () => { replacing = false; await boot(); } }) : null,
        h('button', { type: 'submit', class: 'btn primary', text: 'Create plan' })));
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const f = form.elements;
      try {
        await api('POST', '/api/plan', {
          name: f.name.value, date: f.date.value, location: f.location.value, character: f.character.value,
          budget: f.budget.value, starter: f.starter.checked, force: replacing,
        });
        replacing = false;
        await boot();
        toast('Plan created. Have a great shoot!');
      } catch (err) {
        error.textContent = err.message;
        error.hidden = false;
      }
    });
    app.replaceChildren(h('div', { class: 'welcome' },
      h('div', { class: 'hero' },
        h('h1', { text: 'Plan your shoot around the light' }),
        h('p', { class: 'sub', text: 'Shot list, gear, budget and a timeline built around golden hour and blue hour, all in one place.' })),
      form));
    form.elements.name.focus();
  }

  // ------------------------------------------------------------------ shell
  const mount = {};
  function buildShell() {
    const app = $('#app');
    mount.hero = h('section', { class: 'hero' });
    mount.stats = h('section', { class: 'stats', 'aria-label': 'Progress' });
    mount.tabs = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Sections' });
    mount.panels = {};
    const panelEls = TABS.map(([id]) => {
      const el = h('section', { class: 'panel', id: 'panel-' + id, role: 'tabpanel', 'aria-labelledby': 'tab-' + id, hidden: id !== tab });
      mount.panels[id] = el;
      return el;
    });
    app.replaceChildren(h('div', { class: 'shell' },
      h('header', { class: 'topbar' },
        h('div', { class: 'brand' }, h('img', { src: '/favicon.svg', alt: '' }), 'Pandawa'),
        h('div', { class: 'topbar-actions' },
          h('button', { class: 'btn ghost icon', type: 'button', 'aria-label': 'Switch light or dark theme', title: 'Theme', onclick: cycleTheme }, icon('contrast')))),
      mount.hero, mount.stats, mount.tabs, panelEls));
    mount.tabs.addEventListener('keydown', (ev) => {
      if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
      const i = TABS.findIndex((t) => t[0] === tab);
      const next = TABS[(i + (ev.key === 'ArrowRight' ? 1 : TABS.length - 1)) % TABS.length][0];
      showTab(next);
      $('#tab-' + next).focus();
    });
  }

  function showTab(id) {
    tab = id;
    try { history.replaceState(null, '', '#' + id); } catch (_) { /* ignore */ }
    for (const [key, el] of Object.entries(mount.panels)) el.hidden = key !== id;
    paintTabs();
    if (id === 'export') paintExport();
    if (id === 'light') paintLight();
  }

  function paintAll() {
    paintHero(); paintStats(); paintTabs();
    paintSchedule(); paintShots(); paintGear(); paintBudget();
    if (tab === 'export') paintExport();
    if (tab === 'light') paintLight();
  }

  // ------------------------------------------------------------------- hero
  function editPlan() {
    const p = state.plan;
    openForm({
      title: 'Edit your shoot',
      values: { name: p.name, date: p.date, location: p.location, character: p.character, budget: p.budget || '', currency: p.currency, lat: p.lat, lon: p.lon, tz: p.tz },
      fields: [
        { name: 'name', label: 'Name', required: true, wide: true },
        { name: 'date', label: 'Shoot date', type: 'date', required: true },
        { name: 'location', label: 'Location', required: true, datalist: state.options.cities },
        { name: 'character', label: 'Character or concept', wide: true },
        { name: 'budget', label: 'Budget', placeholder: '1.5jt', hint: 'Leave empty for no budget.' },
        { name: 'currency', label: 'Currency' },
        { name: 'lat', label: 'Latitude', type: 'number', step: 'any', advanced: true },
        { name: 'lon', label: 'Longitude', type: 'number', step: 'any', advanced: true },
        { name: 'tz', label: 'Timezone', advanced: true, hint: 'Asia/Jakarta, WIB, WITA, WIT or +07:00' },
      ],
      extra: h('button', {
        type: 'button', class: 'btn danger', text: 'Start a new plan…',
        onclick: () => confirmBox('Start a new plan?', `This replaces ${state.file}. Export your call sheet first if you want to keep it.`, 'Replace my plan', async () => { replacing = true; renderWelcome(state.options.cities); }),
      }),
      onSubmit: async (v) => {
        const body = { name: v.name, date: v.date, location: v.location, character: v.character, budget: v.budget, currency: v.currency, tz: v.tz };
        // Only send coordinates if they changed, so picking a new city can fill them in automatically.
        if (Number(v.lat) !== p.lat || Number(v.lon) !== p.lon) { body.lat = v.lat; body.lon = v.lon; }
        await api('PATCH', '/api/plan', body);
        await reload();
        paintAll();
        toast('Saved');
      },
    });
  }

  function paintHero() {
    const { plan, sun, when } = state;
    const bits = [plan.dateLabel, plan.location];
    if (plan.character) bits.push(plan.character);
    mount.hero.replaceChildren(
      h('button', { type: 'button', class: 'btn icon edit-btn', 'aria-label': 'Edit shoot details', title: 'Edit shoot details', onclick: editPlan }, icon('edit')),
      h('h1', { text: plan.name }),
      h('p', { class: 'sub', text: bits.join(' · ') }),
      h('div', { class: 'hero-row' },
        h('span', { class: 'pill', text: `📅 ${when}` }),
        sun.sunrise ? h('span', { class: 'pill', text: `🌅 Sunrise ${sun.sunrise.text}` }) : null,
        sun.goldenEvening ? h('span', { class: 'pill', text: `✨ Golden hour ${sun.goldenEvening.start}–${sun.goldenEvening.end}` }) : null,
        sun.sunset ? h('span', { class: 'pill', text: `🌇 Sunset ${sun.sunset.text}` }) : null));
  }

  // ------------------------------------------------------------------ stats
  function ring(percent, text, cls) {
    const el = h('div', { class: 'ring ' + (cls || '') }, h('span', { text }));
    el.style.setProperty('--p', clamp(percent, 0, 100));
    return el;
  }

  function paintStats() {
    const { progress: p, budgetSummary: b, plan } = state;
    const budgetPct = plan.budget ? pct(b.planned, plan.budget) : 0;
    mount.stats.replaceChildren(
      h('div', { class: 'card stat' }, ring(pct(p.shotsDone, p.shotsTotal), `${pct(p.shotsDone, p.shotsTotal)}%`),
        h('div', null, h('div', { class: 'label', text: 'Shots' }), h('div', { class: 'value', text: `${p.shotsDone} of ${p.shotsTotal} done` }),
          h('div', { class: 'note', text: p.minutesLeft ? `${p.minutesLeft} min of shooting left` : 'Nothing left to shoot' }))),
      h('div', { class: 'card stat' }, ring(pct(p.gearPacked, p.gearTotal), `${pct(p.gearPacked, p.gearTotal)}%`, 'green'),
        h('div', null, h('div', { class: 'label', text: 'Gear' }), h('div', { class: 'value', text: `${p.gearPacked} of ${p.gearTotal} packed` }),
          h('div', { class: 'note', text: p.gearTotal - p.gearPacked ? `${p.gearTotal - p.gearPacked} still to pack` : 'Everything is packed' }))),
      h('div', { class: 'card stat' + (b.over ? ' over' : '') }, ring(budgetPct, plan.budget ? `${budgetPct}%` : 'Rp', b.over ? '' : 'blue'),
        h('div', null, h('div', { class: 'label', text: 'Budget' }),
          h('div', { class: 'value', text: plan.budget ? (b.over ? `${b.remainingText.replace('-', '')} over` : `${b.remainingText} left`) : `${b.plannedText} planned` }),
          h('div', { class: 'note', text: plan.budget ? `of ${plan.budgetText}, ${b.paidText} paid` : `${b.paidText} paid so far` }))));
  }

  function paintTabs() {
    const counts = { shots: state.shots.length, gear: state.gear.length, budget: state.expenses.length };
    mount.tabs.replaceChildren(...TABS.map(([id, label, ic]) => h('button', {
      class: 'tab', role: 'tab', id: 'tab-' + id, type: 'button', 'aria-selected': String(id === tab), 'aria-controls': 'panel-' + id,
      tabIndex: id === tab ? 0 : -1, onclick: () => showTab(id),
    }, icon(ic), label, counts[id] ? h('span', { class: 'count', text: counts[id] }) : null)));
  }

  // --------------------------------------------------------------- schedule
  function skyStrip(sched) {
    const real = sched.slots.filter((s) => s.kind !== 'light');
    const lo = clamp(Math.floor((Math.min(...sched.slots.map((s) => s.startMin)) - 30) / 60) * 60, 0, 1440);
    const hi = clamp(Math.ceil((Math.max(...real.map((s) => s.endMin)) + 30) / 60) * 60, 0, 1440);
    const span = Math.max(hi - lo, 60);
    const { sun } = state;
    const inWin = (w, m) => w && m >= w.startMin && m < w.endMin;
    const kind = (m) => {
      if (inWin(sun.blueMorning, m) || inWin(sun.blueEvening, m)) return 'blue';
      if (inWin(sun.goldenMorning, m) || inWin(sun.goldenEvening, m)) return 'golden';
      if (sun.sunrise && sun.sunset && m >= sun.sunrise.min && m < sun.sunset.min) return 'day';
      return 'night';
    };
    const segs = [];
    for (let m = lo; m < hi; m += 5) {
      const k = kind(m);
      const last = segs[segs.length - 1];
      if (last && last.k === k) last.end = m + 5; else segs.push({ k, start: m, end: m + 5 });
    }
    const place = (el, start, end) => {
      el.style.left = `${((clamp(start, lo, hi) - lo) / span) * 100}%`;
      el.style.width = `${((clamp(end, lo, hi) - clamp(start, lo, hi)) / span) * 100}%`;
      return el;
    };
    const step = span <= 480 ? 60 : 120;
    const ticks = [];
    for (let m = Math.ceil(lo / step) * step; m <= hi; m += step) ticks.push(h('span', { text: hhmm(m) }));
    return h('div', { class: 'card strip' },
      h('h3', { text: 'Your day against the light' }),
      h('div', { class: 'sky', role: 'img', 'aria-label': 'Sky colours across your shoot day: night, blue hour, golden hour and daylight' },
        segs.map((s) => place(h('i', { class: s.k }), s.start, s.end))),
      h('div', { class: 'blocks', 'aria-hidden': 'true' },
        real.map((s) => place(h('b', { class: s.kind, title: `${s.start}–${s.end} ${s.label}` }), s.startMin, s.endMin))),
      h('div', { class: 'ticks' }, ticks),
      h('div', { class: 'legend' },
        ...[['Shooting', 'var(--gold)'], ['Prep', 'var(--blue)'], ['Travel / wrap', 'var(--muted)'], ['Golden hour', '#f2a65a'], ['Blue hour', '#4b5fd1'], ['Daylight', 'var(--day)']]
          .map(([label, c]) => { const s = h('span', { text: label }); s.style.setProperty('--c', c); return s; })));
  }

  function slotRow(slot) {
    const isLight = slot.kind === 'light';
    return h('li', { class: `tl ${slot.kind}` },
      h('time', { text: isLight ? slot.start : `${slot.start}–${slot.end}` }),
      h('div', { class: 'dot' }, h('b')),
      h('div', null,
        h('div', { class: 'what', text: isLight ? `✦ ${slot.label}` : slot.label }),
        isLight ? null : h('div', { class: 'meta', text: `${slot.minutes} min` })),
      h('div', { class: 'act' }, slot.shotId != null ? checkbox(false, `Mark "${slot.label}" as done`, () => mutate(() => api('PATCH', `/api/shots/${slot.shotId}`, { done: true }), 'Shot done')) : null));
  }

  function numberField(label, key) {
    return h('label', { class: 'field' }, h('span', { text: label }),
      h('input', {
        type: 'number', min: 0, max: 600, step: 5, value: opts[key], inputMode: 'numeric',
        onchange: async (ev) => {
          const n = Number(ev.target.value);
          opts[key] = Number.isFinite(n) && n >= 0 ? Math.round(n) : opts[key];
          await mutate(() => Promise.resolve());
        },
      }));
  }

  function paintSchedule() {
    const el = mount.panels.schedule;
    const sched = state.schedule;
    const focused = document.activeElement && el.contains(document.activeElement) ? document.activeElement.getAttribute('data-keep') : null;
    const settings = h('div', { class: 'settings-row' },
      h('div', { class: 'seg', role: 'group', 'aria-label': 'Session' },
        ['evening', 'morning'].map((s) => h('button', {
          type: 'button', 'aria-pressed': String(opts.session === s), text: s === 'evening' ? '🌇 Sunset' : '🌅 Sunrise',
          onclick: () => { opts.session = s; mutate(() => Promise.resolve()); },
        }))),
      numberField('Travel (min)', 'travel'), numberField('Prep (min)', 'prep'), numberField('Wrap (min)', 'wrap'));
    const head = h('div', { class: 'panel-head' }, h('div', null, h('h2', { text: 'Shoot-day timeline' }), h('p', { text: 'Built backwards from the light, so every shot lands in the window it needs.' })));
    if (!sched) {
      el.replaceChildren(head, settings, emptyState('Nothing to schedule yet', state.scheduleError || 'Add a shot to see your timeline.', h('button', { class: 'btn primary', type: 'button', onclick: () => { showTab('shots'); addShot(); } }, icon('plus'), 'Add a shot')));
      return;
    }
    el.replaceChildren(head, settings,
      ...(sched.warnings || []).map((w) => h('div', { class: 'notice', style: 'margin-bottom:.6rem' }, icon('alert'), h('span', { text: w }))),
      skyStrip(sched),
      h('div', { class: 'card section' }, h('ol', { class: 'timeline' }, sched.slots.map(slotRow))));
    void focused;
  }

  // ------------------------------------------------------------------ shots
  const shotFields = () => [
    { name: 'title', label: 'Shot', required: true, wide: true, placeholder: 'Full-body hero pose' },
    { name: 'light', label: 'Light it needs', type: 'select', options: state.options.lights, labels: LIGHT_LABEL },
    { name: 'minutes', label: 'Minutes', type: 'number', min: 1, max: 1440, required: true },
    { name: 'pose', label: 'Pose', wide: true },
    { name: 'angle', label: 'Angle' },
    { name: 'lens', label: 'Lens' },
    { name: 'ref', label: 'Reference link or note', wide: true, placeholder: 'https://…' },
  ];

  function addShot() {
    openForm({
      title: 'Add a shot', submitLabel: 'Add shot', fields: shotFields(), values: { light: 'any', minutes: 15 },
      onSubmit: async (v) => { await api('POST', '/api/shots', v); await reload(); paintAll(); toast('Shot added'); },
    });
  }

  function editShot(s) {
    openForm({
      title: 'Edit shot', fields: shotFields(), values: s,
      onSubmit: async (v) => { await api('PATCH', `/api/shots/${s.id}`, v); await reload(); paintAll(); toast('Saved'); },
    });
  }

  function shotCard(s) {
    const ref = /^https?:\/\//i.test(s.ref) ? h('a', { href: s.ref, target: '_blank', rel: 'noopener noreferrer', text: s.ref }) : s.ref;
    return h('article', { class: 'card item' + (s.done ? ' done' : '') },
      checkbox(s.done, `Mark "${s.title}" as ${s.done ? 'not done' : 'done'}`, (v) => mutate(() => api('PATCH', `/api/shots/${s.id}`, { done: v }))),
      h('div', null,
        h('div', { class: 'title', text: s.title }),
        h('div', { class: 'chips' }, lightChip(s.light), h('span', { class: 'chip', text: `${s.minutes} min` }),
          ...[s.pose, s.angle, s.lens].filter(Boolean).map((t) => h('span', { class: 'chip', text: t }))),
        s.ref ? h('div', { class: 'ref' }, ref) : null),
      h('div', { class: 'actions' }, iconBtn('edit', `Edit ${s.title}`, () => editShot(s)),
        iconBtn('trash', `Delete ${s.title}`, () => confirmBox('Delete this shot?', s.title, 'Delete', async () => { await api('DELETE', `/api/shots/${s.id}`); await reload(); paintAll(); toast('Shot deleted'); }), 'danger')));
  }

  function paintShots() {
    const el = mount.panels.shots;
    const shots = state.shots.filter((s) => shotFilter === 'all' || (shotFilter === 'todo' ? !s.done : s.done));
    el.replaceChildren(
      h('div', { class: 'panel-head' },
        h('div', null, h('h2', { text: 'Shot list' }), h('p', { text: `${state.progress.minutesLeft} min of shooting still to do` })),
        h('div', { style: 'display:flex;gap:.5rem;flex-wrap:wrap' },
          h('div', { class: 'seg', role: 'group', 'aria-label': 'Filter shots' },
            [['all', 'All'], ['todo', 'To do'], ['done', 'Done']].map(([k, label]) => h('button', { type: 'button', text: label, 'aria-pressed': String(shotFilter === k), onclick: () => { shotFilter = k; paintShots(); } }))),
          h('button', { class: 'btn primary', type: 'button', onclick: addShot }, icon('plus'), 'Add shot'))),
      shots.length
        ? h('div', { class: 'cards' }, shots.map(shotCard))
        : emptyState(state.shots.length ? 'Nothing here' : 'No shots yet', state.shots.length ? 'Try another filter.' : 'List the photos you want. Pandawa will fit them into the right light.',
          state.shots.length ? null : h('button', { class: 'btn primary', type: 'button', onclick: addShot }, icon('plus'), 'Add your first shot')));
  }

  // ------------------------------------------------------------------- gear
  function gearForm(item) {
    return {
      fields: [
        { name: 'name', label: 'Item', required: true, wide: true },
        { name: 'category', label: 'Category', type: 'select', options: state.options.categories },
        { name: 'qty', label: 'Quantity', type: 'number', min: 1, max: 999, required: true },
      ],
      values: item || { category: 'costume', qty: 1 },
    };
  }

  function paintGear() {
    const el = mount.panels.gear;
    const name = h('input', { type: 'text', placeholder: 'Spare wig cap', 'aria-label': 'Gear item', required: true, autocomplete: 'off' });
    const category = h('select', { 'aria-label': 'Category' }, state.options.categories.map((c) => h('option', { value: c, text: c })));
    const qty = h('input', { type: 'number', min: 1, max: 999, value: 1, 'aria-label': 'Quantity', style: 'width:5.5rem' });
    const form = h('form', { class: 'inline-form' }, name, category, qty,
      h('button', { class: 'btn primary', type: 'submit' }, icon('plus'), 'Add'));
    form.addEventListener('submit', (ev) => {
      ev.preventDefault();
      mutate(() => api('POST', '/api/gear', { name: name.value, category: category.value, qty: qty.value }), 'Gear added');
    });
    const groups = state.options.categories.map((c) => [c, state.gear.filter((g) => g.category === c)]).filter(([, items]) => items.length);
    el.replaceChildren(
      h('div', { class: 'panel-head' }, h('div', null, h('h2', { text: 'Gear and costume' }), h('p', { text: `${state.progress.gearTotal - state.progress.gearPacked} still to pack` }))),
      form,
      groups.length ? groups.map(([c, items]) => h('div', { class: 'group' },
        h('div', { class: 'group-head' }, h('span', { text: c }), h('small', { text: `${items.filter((g) => g.packed).length}/${items.length} packed` })),
        h('div', { class: 'rows' }, items.map((g) => h('div', { class: 'card row' + (g.packed ? ' done' : '') },
          checkbox(g.packed, `Mark "${g.name}" as ${g.packed ? 'not packed' : 'packed'}`, (v) => mutate(() => api('PATCH', `/api/gear/${g.id}`, { packed: v }))),
          h('span', { class: 'name', text: g.name }),
          g.qty !== 1 ? h('span', { class: 'chip', text: `×${g.qty}` }) : h('span'),
          h('div', { class: 'actions' },
            iconBtn('edit', `Edit ${g.name}`, () => { const f = gearForm(g); openForm({ title: 'Edit gear', fields: f.fields, values: f.values, onSubmit: async (v) => { await api('PATCH', `/api/gear/${g.id}`, v); await reload(); paintAll(); toast('Saved'); } }); }),
            iconBtn('trash', `Delete ${g.name}`, () => confirmBox('Delete this item?', g.name, 'Delete', async () => { await api('DELETE', `/api/gear/${g.id}`); await reload(); paintAll(); toast('Item deleted'); }), 'danger')))))))
        : emptyState('Nothing to pack yet', 'Add your costume, props, makeup and camera gear above.'));
  }

  // ----------------------------------------------------------------- budget
  function paintBudget() {
    const el = mount.panels.budget;
    const b = state.budgetSummary;
    const { plan } = state;
    const denom = Math.max(plan.budget, b.planned, 1);
    const paidEl = h('i', { class: 'paid' });
    paidEl.style.width = `${(b.paid / denom) * 100}%`;
    const plannedEl = h('i', { class: 'planned' });
    plannedEl.style.width = `${((b.planned - b.paid) / denom) * 100}%`;
    const label = h('input', { type: 'text', placeholder: 'Photographer', 'aria-label': 'Expense', required: true, autocomplete: 'off' });
    const amount = h('input', { type: 'text', placeholder: '300k', 'aria-label': 'Amount', required: true, autocomplete: 'off', style: 'width:8rem' });
    const paid = h('input', { type: 'checkbox' });
    const form = h('form', { class: 'inline-form' }, label, amount,
      h('label', { class: 'field', style: 'grid-auto-flow:column;align-items:center;gap:.4rem' }, paid, h('span', { text: 'Paid' })),
      h('button', { class: 'btn primary', type: 'submit' }, icon('plus'), 'Add'));
    form.addEventListener('submit', (ev) => {
      ev.preventDefault();
      mutate(() => api('POST', '/api/expenses', { label: label.value, amount: amount.value, paid: paid.checked }), 'Expense added');
    });
    const summary = h('div', { class: 'card section', style: 'margin-bottom:.9rem' },
      h('div', { class: 'meter' + (b.over ? ' over' : ''), role: 'img', 'aria-label': `${b.paidText} paid, ${b.toPayText} still to pay` }, paidEl, plannedEl),
      h('div', { class: 'sumgrid' },
        plan.budget ? h('div', null, h('small', { text: 'Budget' }), h('strong', { text: plan.budgetText })) : null,
        h('div', null, h('small', { text: 'Planned' }), h('strong', { text: b.plannedText })),
        h('div', null, h('small', { text: 'Paid' }), h('strong', { text: b.paidText })),
        h('div', null, h('small', { text: 'Still to pay' }), h('strong', { text: b.toPayText })),
        plan.budget ? h('div', null, h('small', { text: b.over ? 'Over budget by' : 'Left to plan' }), h('strong', { class: b.over ? 'chip red' : '', text: b.remainingText.replace('-', '') })) : null),
      plan.budget ? null : h('p', { class: 'hint', style: 'margin-top:.7rem', text: 'Set a total budget with the edit button at the top to see how much is left.' }));
    el.replaceChildren(
      h('div', { class: 'panel-head' }, h('div', null, h('h2', { text: 'Budget' }), h('p', { text: 'Type amounts the way you say them: 300k, 1.5jt, 2500000.' }))),
      summary, form,
      state.expenses.length
        ? h('div', { class: 'rows' }, state.expenses.map((e) => h('div', { class: 'card row' + (e.paid ? ' done' : '') },
          checkbox(e.paid, `Mark "${e.label}" as ${e.paid ? 'unpaid' : 'paid'}`, (v) => mutate(() => api('PATCH', `/api/expenses/${e.id}`, { paid: v }))),
          h('span', { class: 'name', text: e.label }),
          h('span', { class: 'amount', text: e.amountText }),
          h('div', { class: 'actions' },
            iconBtn('edit', `Edit ${e.label}`, () => openForm({
              title: 'Edit expense', values: e,
              fields: [{ name: 'label', label: 'What for', required: true, wide: true }, { name: 'amount', label: 'Amount', required: true, hint: '300k or 1.5jt also work' }],
              onSubmit: async (v) => { await api('PATCH', `/api/expenses/${e.id}`, v); await reload(); paintAll(); toast('Saved'); },
            })),
            iconBtn('trash', `Delete ${e.label}`, () => confirmBox('Delete this expense?', e.label, 'Delete', async () => { await api('DELETE', `/api/expenses/${e.id}`); await reload(); paintAll(); toast('Expense deleted'); }), 'danger')))))
        : emptyState('No expenses yet', 'Add costume rental, the photographer, transport and anything else you will pay for.'));
  }

  // ------------------------------------------------------------------ light
  async function paintLight() {
    const el = mount.panels.light;
    lightDate = lightDate || state.plan.date;
    let sun;
    try { sun = await api('GET', `/api/sun?date=${encodeURIComponent(lightDate)}`); } catch (err) { toast(err.message, true); return; }
    const win = (w) => (w ? `${w.start} – ${w.end}` : 'n/a');
    const at = (p) => (p ? p.text : '--:--');
    const card = (name, value, color) => { const c = h('div', { class: 'lightcard' }, h('div', { class: 'swatch' }), h('div', null, h('small', { text: name }), h('strong', { text: value }))); c.style.setProperty('--c', color); return c; };
    const date = h('input', { type: 'date', value: lightDate, 'aria-label': 'Date', onchange: (ev) => { if (ev.target.value) { lightDate = ev.target.value; paintLight(); } } });
    el.replaceChildren(
      h('div', { class: 'panel-head' },
        h('div', null, h('h2', { text: 'Light' }), h('p', { text: `Sun times at ${state.plan.location}. Try other dates to find your best evening.` })),
        h('div', { style: 'display:flex;gap:.5rem;align-items:center' }, date,
          lightDate !== state.plan.date ? h('button', { class: 'btn small', type: 'button', text: 'Shoot day', onclick: () => { lightDate = state.plan.date; paintLight(); } }) : null)),
      h('div', { class: 'lightgrid' },
        card('Blue hour (morning)', win(sun.blueMorning), '#4b5fd1'),
        card('Golden hour (morning)', win(sun.goldenMorning), '#f2a65a'),
        card('Sunrise', at(sun.sunrise), '#f6c36b'),
        card('Solar noon', at(sun.solarNoon), '#8cc7e8'),
        card('Sunset', at(sun.sunset), '#e8913a'),
        card('Golden hour (evening)', win(sun.goldenEvening), '#f08a4b'),
        card('Blue hour (evening)', win(sun.blueEvening), '#3a3f9a')));
  }

  // ----------------------------------------------------------------- export
  async function paintExport() {
    const el = mount.panels.export;
    const head = h('div', { class: 'panel-head' }, h('div', null, h('h2', { text: 'Call sheet' }), h('p', { text: 'A Markdown sheet with light times, timeline, shots, gear and budget. Send it to your photographer.' })));
    if (!state.schedule) {
      el.replaceChildren(head, emptyState('Add a shot first', 'The call sheet needs at least one shot that is not done yet.'));
      return;
    }
    let text;
    try { text = await api('GET', '/api/export?' + query()); } catch (err) { el.replaceChildren(head, emptyState('Can’t build the sheet', err.message)); return; }
    const copy = h('button', { class: 'btn', type: 'button', onclick: async () => {
      try { await navigator.clipboard.writeText(text); toast('Copied to clipboard'); } catch (_) { toast('Copy isn’t available here. Use Download instead.', true); }
    } }, icon('copy'), 'Copy');
    const download = h('a', { class: 'btn primary', href: '/api/export?' + query(), download: 'callsheet.md' }, icon('download'), 'Download');
    el.replaceChildren(head, h('div', { class: 'card section' },
      h('div', { style: 'display:flex;gap:.5rem;margin-bottom:.8rem;flex-wrap:wrap' }, copy, download),
      h('pre', { class: 'sheet', text })));
  }

  // ------------------------------------------------------------------- boot
  async function boot() {
    applyTheme(savedTheme());
    dialog();
    try {
      await reload();
    } catch (err) {
      $('#app').replaceChildren(h('p', { class: 'loading', text: err.message }));
      return;
    }
    if (!state.exists || replacing) {
      renderWelcome(state.cities || (state.options && state.options.cities));
      return;
    }
    buildShell();
    paintAll();
  }

  boot();
})();
