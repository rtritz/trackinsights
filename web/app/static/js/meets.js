// The Results page (templates/meets.html): one meet at a time under a
// two-row header -- YEAR, GENDER and MEET (a box that opens the season's
// meets, with Find your school on top). Every
// choice reloads just the content (/api/meets/view) and keeps the address in
// step (?year=&gender=&meet=&event=&school=), so links, Back and Forward all
// work. A meet is named by level and number ("regional-2"), never by host --
// hosts rotate -- so changing the year or gender stays on the same meet (the
// server falls back to the latest posted meet if that one isn't posted), and
// on the same event when the new meet has it.
document.addEventListener('DOMContentLoaded', () => {
  const app = document.getElementById('meets-app');
  if (!app) return;
  const esc = TI.esc;
  const view = document.getElementById('meets-view');
  const meetBtn = document.getElementById('meet-button');
  const meetText = document.getElementById('meet-button-text');
  const search = document.getElementById('meet-search');
  const controls = document.getElementById('meets-controls');
  const popover = document.getElementById('meet-popover');
  const popBody = document.getElementById('meet-pop-body');
  const popFoot = document.getElementById('meet-pop-foot');
  const yearBtns = [...document.querySelectorAll('#year-seg [data-year]')];
  const yearSel = document.getElementById('year-select');
  const popGenderBtns = [...document.querySelectorAll('#pop-gender [data-pop-gender]')];
  const SEG_ON = app.dataset.segOn.split(' ');
  const SEG_OFF = app.dataset.segOff.split(' ');

  const params = new URLSearchParams(location.search);
  const state = {
    year: Number(app.dataset.year) || null,
    gender: app.dataset.gender || null,
    meet: app.dataset.meet || null,
    event: params.get('event') || location.hash.slice(1) || null,   // #anchor: older links
    school: Number(params.get('school')) || null,
  };

  // ---- The season's meets (meet_results.meets_menu), one fetch per season.
  const menus = {};
  try {
    const first = JSON.parse(document.getElementById('meets-menu-data').textContent || 'null');
    if (first) menus[first.year] = first;
  } catch (e) { /* no menu: the popover stays empty */ }
  const loadMenu = async year => {
    if (!year || year in menus) return menus[year];
    try { menus[year] = await TI.fetchJSON(`/api/meets/${year}/menu`); } catch (e) { menus[year] = null; }
    return menus[year];
  };
  const tourney = (g = state.gender) => menus[state.year]?.genders?.[g] || null;
  // Every meet of the tournament in order, each Sectional with its Regional.
  const allMeets = t => {
    if (!t) return [];
    const out = t.state ? [{ ...t.state, parent: null }] : [];
    t.regionals.forEach(r => {
      out.push({ ...r, parent: null });
      r.sectionals.forEach(s => out.push({ ...s, parent: r }));
    });
    t.other.forEach(s => out.push({ ...s, parent: null }));
    return out;
  };
  const schoolName = i => menus[state.year]?.schools?.[i]?.[1] || '';
  const schoolId = i => menus[state.year]?.schools?.[i]?.[0];
  const schoolIndex = id => (menus[state.year]?.schools || []).findIndex(s => s[0] === id);

  // How a meet is written: lists "10 - West Lafayette"; the closed box
  // "Sectional: 10 - West Lafayette"; State is always "State Meet".
  const short = m => (m.type === 'State' ? 'State Meet' : `${m.num}${m.host ? ` - ${m.host}` : ''}`);
  const full = m => (m.type === 'State' ? 'State Meet' : `${m.type} ${short(m)}`);
  const boxLabel = m => (m.type === 'State' ? 'State Meet' : `${m.type}: ${short(m)}`);

  // ---- The address: every choice that is set.
  const pageUrl = () => {
    const p = new URLSearchParams();
    if (state.year) p.set('year', state.year);
    if (state.gender) p.set('gender', state.gender.toLowerCase());
    if (state.meet) p.set('meet', state.meet);
    if (state.event) p.set('event', state.event);
    if (state.school) p.set('school', state.school);
    return `${location.pathname}?${p}`;
  };
  const fromUrl = () => {
    const p = new URLSearchParams(location.search);
    const g = (p.get('gender') || '').toLowerCase();
    state.year = Number(p.get('year')) || null;
    state.gender = g === 'boys' ? 'Boys' : g === 'girls' ? 'Girls' : null;
    state.meet = (p.get('meet') || '').toLowerCase() || null;
    state.event = p.get('event') || null;
    state.school = Number(p.get('school')) || null;
  };

  // ---- The controls show the state.
  const setSeg = (b, on) => {
    b.setAttribute('aria-checked', on ? 'true' : 'false');
    SEG_ON.forEach(c => b.classList.toggle(c, on));
    SEG_OFF.forEach(c => b.classList.toggle(c, !on));
  };
  const meetLabel = () => {
    const m = allMeets(tourney()).find(x => x.key === state.meet);
    return m ? `${state.gender} · ${boxLabel(m)}` : (state.meet ? meetText.textContent : 'Choose a meet');
  };
  // The meet card's standings: the faint corner chevron hides / shows them
  // (one choice, kept for every meet); "Show all N teams" the full list.
  const STANDINGS_KEY = 'ti-meets-standings-collapsed';
  const flip = (btn, open) => {
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    btn.querySelectorAll('[data-open]').forEach(el => { el.hidden = !open; });
    btn.querySelectorAll('[data-closed]').forEach(el => { el.hidden = open; });
  };
  const initStandings = () => {
    const body = document.getElementById('standings-body');
    const toggle = document.getElementById('standings-toggle');
    const all = document.getElementById('all-teams');
    const allBtn = document.getElementById('all-teams-toggle');
    if (!body || !toggle) return;
    const show = open => {
      body.hidden = !open;
      if (strip) strip.hidden = open;
      toggle.hidden = !open;   // collapsed, the whole strip is the control
      const label = open ? 'Hide team standings' : 'Show team standings';
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      toggle.title = label;
      toggle.setAttribute('aria-label', label);
      toggle.querySelector('svg')?.classList.toggle('rotate-180', !open);
    };
    const strip = document.getElementById('standings-collapsed');
    let collapsed = false;
    try { collapsed = localStorage.getItem(STANDINGS_KEY) === '1'; } catch (e) { /* storage off */ }
    show(!collapsed);
    toggle.addEventListener('click', () => {
      const open = body.hidden;
      show(open);
      if (!open) strip?.focus();   // the button just hid: keep the keyboard's place
      try { localStorage.setItem(STANDINGS_KEY, open ? '0' : '1'); } catch (e) { /* storage off */ }
    });
    strip?.addEventListener('click', () => {
      show(true);
      toggle.focus();
      try { localStorage.setItem(STANDINGS_KEY, '0'); } catch (e) { /* storage off */ }
    });
    allBtn?.addEventListener('click', () => {
      const open = all.hidden;
      all.hidden = !open;
      flip(allBtn, open);
    });
  };
  const paintControls = () => {
    yearBtns.forEach(b => setSeg(b, Number(b.dataset.year) === state.year));
    if (yearSel && state.year) yearSel.value = String(state.year);
    meetText.textContent = meetLabel();
  };

  // ---- The event selector inside a meet's results. Shows `wanted` if the meet
  // has it, else the first event; returns the event shown.
  const initEvents = wanted => {
    const tracks = document.getElementById('event-tracks');
    const results = document.getElementById('results');
    const btns = [...view.querySelectorAll('.event-btn')];
    const panels = [...view.querySelectorAll('.event-panel')];
    if (!btns.length) return null;
    const setOn = (b, on) => {
      (b.dataset.on || '').split(' ').filter(Boolean).forEach(c => b.classList.toggle(c, on));
      (b.dataset.off || '').split(' ').filter(Boolean).forEach(c => b.classList.toggle(c, !on));
    };
    const showEvent = (i, fromClick) => {
      let slug = null;
      btns.forEach(b => {
        const on = Number(b.dataset.event) === i;
        b.setAttribute('aria-selected', on ? 'true' : 'false');
        b.tabIndex = on ? 0 : -1;
        setOn(b, on);
        if (on) {
          slug = b.dataset.slug;
          // Keep the chosen pill in view in the sideways-scrolling row
          // (sideways only, so the page itself doesn't jump).
          if (tracks && tracks.scrollWidth > tracks.clientWidth) {
            const left = b.offsetLeft - tracks.clientWidth / 2 + b.offsetWidth / 2;
            tracks.scrollTo({ left: Math.max(0, left), behavior: fromClick ? 'smooth' : 'auto' });
          }
        }
      });
      panels.forEach((p, j) => p.toggleAttribute('hidden', j !== i));
      if (fromClick) {
        state.event = slug;
        history.replaceState(null, '', pageUrl());
        const top = results?.getBoundingClientRect().top ?? 0;
        if (top < 0) window.scrollBy({ top: top - 8, behavior: 'smooth' });
      }
      return slug;
    };
    btns.forEach(b => b.addEventListener('click', () => showEvent(Number(b.dataset.event), true)));
    tracks?.addEventListener('keydown', ev => {
      if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
      const cur = btns.findIndex(b => b.getAttribute('aria-selected') === 'true');
      const next = btns[(cur + (ev.key === 'ArrowRight' ? 1 : btns.length - 1)) % btns.length];
      next.focus();
      showEvent(Number(next.dataset.event), true);
    });
    const match = btns.find(b => b.dataset.slug === wanted);
    return showEvent(match ? Number(match.dataset.event) : 0, false);
  };

  // ---- A school's playoff path this season: Sectional -> Regional -> State,
  // each with where it stands for that school: 'go' (it competed; posted),
  // 'Not posted yet', or 'No qualifiers' (posted, but the school had no one).
  const playoffPath = (t, s) => {
    const meets = allMeets(t);
    const secs = meets.filter(m => m.type === 'Sectional');
    const regs = meets.filter(m => m.type === 'Regional');
    const sec = secs.find(m => m.schools.includes(s)) || null;
    const reg = (sec && sec.parent && regs.find(r => r.key === sec.parent.key)) || regs.find(r => r.schools.includes(s)) || null;
    const status = (m, pool) => {
      if (!m) return pool.some(x => !x.posted) ? 'Not posted yet' : 'No qualifiers';
      if (!m.posted) return 'Not posted yet';
      return m.schools.includes(s) ? 'go' : 'No qualifiers';
    };
    return [
      { round: 'Sectional', m: sec, status: status(sec, secs) },
      { round: 'Regional', m: reg, status: status(reg, regs) },
      { round: 'State', m: t.state, status: status(t.state, t.state ? [t.state] : []) },
    ];
  };
  const norm = x => String(x || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const hosted = (m, name) => {
    const h = norm(m?.host), n = norm(name);
    return Boolean(h && n && (h === n || n.startsWith(`${h} `) || h.startsWith(`${n} `)));
  };
  const enteredThisSeason = id => {
    const i = schoolIndex(id);
    return i >= 0 && allMeets(tourney()).some(m => m.schools.includes(i));
  };

  // ---- The school picked from the search: its rows softly tinted (no
  // chip -- the user found one clutter). Picking a meet from the browse grid,
  // or the page title, drops it.
  const paintSchool = () => {
    view.querySelectorAll('.mr-hl').forEach(el => el.classList.remove('mr-hl'));
    if (state.school) view.querySelectorAll(`li[data-school="${state.school}"]`).forEach(el => el.classList.add('mr-hl'));
  };

  // ---- A row opened from a feeder pill: open its fold if needed, bring it
  // into view and flash it (~2 seconds).
  const flashRow = target => {
    const panel = view.querySelector('.event-panel:not([hidden])');
    if (!panel || !target) return false;
    const row = target.athlete
      ? panel.querySelector(`.mr-row[data-athlete="${target.athlete}"]`)
      : panel.querySelector(`.mr-row[data-school="${target.school}"]:not([data-athlete])`);
    if (!row) return false;
    const fold = row.closest('details');
    if (fold) fold.open = true;
    row.scrollIntoView({ block: 'center', behavior: 'smooth' });
    row.classList.remove('mr-flash');
    void row.offsetWidth;   // restart the animation
    row.classList.add('mr-flash');
    row.addEventListener('animationend', () => row.classList.remove('mr-flash'), { once: true });
    return true;
  };

  // ---- Load the content for the state. push: a new history entry (a new
  // meet, year or gender); otherwise the current entry is updated.
  let inflight = null;
  const load = async ({ push = true, flash = null } = {}) => {
    inflight?.abort();
    const ctrl = new AbortController();
    inflight = ctrl;
    view.setAttribute('aria-busy', 'true');
    view.classList.add('opacity-60', 'transition-opacity');
    const p = new URLSearchParams();
    if (state.year) p.set('year', state.year);
    if (state.gender) p.set('gender', state.gender);
    if (state.meet) p.set('meet', state.meet);
    let data;
    try {
      data = await TI.fetchJSON(`/api/meets/view?${p}`, { signal: ctrl.signal });
    } catch (e) {
      if (e.name === 'AbortError') return;
      data = { html: '<section class="ti-card mt-6 px-5 py-12 text-center text-base-content/60">Results couldn\'t be loaded. Please try again.</section>', title: 'Meet Results' };
    }
    if (inflight !== ctrl) return;
    // What the server actually showed (an unposted meet falls back).
    if (data.year) state.year = data.year;
    state.gender = data.gender || null;   // the landing (no meet) may have none
    state.meet = data.meet || null;
    await loadMenu(state.year);
    if (inflight !== ctrl) return;
    if (state.school && !enteredThisSeason(state.school)) state.school = null;   // no entries this season/gender
    view.innerHTML = data.html;
    view.removeAttribute('aria-busy');
    view.classList.remove('opacity-60');
    document.title = `${data.title} - Track Insights`;
    state.event = initEvents(state.event) || state.event;
    paintControls();
    paintSchool();
    initStandings();
    if (!popover.hidden) render();   // keep an open popover in step (the meet shown may have changed)
    if (push) history.pushState(null, '', pageUrl()); else history.replaceState(null, '', pageUrl());
    if (flash && !flashRow(flash)) document.getElementById('results')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  // ---- MEET: the box opens one popover -- Find your school on top, the
  // season's meets (or, as you type, playoff paths) beneath.
  let active = -1;   // the option the arrow keys are on
  let optId = 0;
  const options = () => [...popBody.querySelectorAll('[data-opt]')];
  const setActive = i => {
    const opts = options();
    opts.forEach(o => o.classList.remove('ring-2', 'ring-primary/50'));
    active = opts.length && i >= 0 ? Math.min(i, opts.length - 1) : -1;
    const o = opts[active];
    if (o) {
      o.classList.add('ring-2', 'ring-primary/50');
      o.scrollIntoView({ block: 'nearest' });
      search.setAttribute('aria-activedescendant', o.id);
    } else {
      search.removeAttribute('aria-activedescendant');
    }
  };
  const chev = '<svg class="h-3.5 w-3.5 shrink-0 opacity-60" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M7.2 14.8a.75.75 0 0 1 .04-1.06L11.2 10 7.24 6.26a.75.75 0 1 1 1.02-1.1l4.5 4.3a.75.75 0 0 1 0 1.1l-4.5 4.3a.75.75 0 0 1-1.06-.06Z" clip-rule="evenodd"/></svg>';
  // An option: a div the arrow keys and clicks reach; or, not posted yet,
  // plain gray text that can't be chosen ("Not posted yet" on hover).
  const opt = (m, inner, cls, { on = '', school = null, gender = null } = {}) => {
    if (!m.posted) {
      return `<div role="option" aria-disabled="true" title="Not posted yet" class="${cls} cursor-default !text-base-content/30">${inner}</div>`;
    }
    const sel = m.key === state.meet && (gender === null || gender === state.gender) && (school === null || school === state.school);
    return `<div role="option" id="meet-opt-${++optId}" data-opt data-key="${esc(m.key)}"${school !== null ? ` data-school="${school}"` : ''}${gender ? ` data-gender="${gender}"` : ''}
      aria-selected="${sel}" title="${esc(full(m))}" class="${cls} cursor-pointer ${sel ? on : ''}">${inner}</div>`;
  };

  // Browse: three levels, three looks -- State a light gray tile across the
  // top; each Regional a card with a gray header band; its Sectionals compact rows under it, a gray "S9" before the host.
  // Four Regionals across on wide screens, two on tablets, one on phones.
  const renderBrowse = () => {
    const t = tourney(popGender);
    if (!t) { popBody.innerHTML = '<p class="px-2 py-3 text-sm text-base-content/55">No meets this season.</p>'; popFoot.hidden = true; return; }
    const current = allMeets(t).find(m => m.key === state.meet);
    const group = current?.parent?.key || (current?.type === 'Regional' ? current.key : null);
    const stateTile = t.state ? opt(t.state,
      `<span class="flex items-center gap-2"><span class="font-impact text-base italic tracking-wide">State Meet</span>${t.state.host ? `<span class="truncate text-xs font-normal text-base-content/55">${esc(t.state.host)}</span>` : ''}</span>${chev}`,
      'mb-2 flex items-center justify-between gap-2 rounded-lg bg-base-200 px-3 py-1.5 text-sm font-semibold text-base-content transition hover:bg-base-300',
      { gender: popGender, on: 'ring-2 ring-base-content/40' }) : '';
    const sect = s => opt(s,
      `<span class="w-7 shrink-0 text-[11px] font-semibold tabular-nums text-base-content/45">S${s.num}</span><span class="truncate">${esc(s.host || `Sectional ${s.num}`)}</span>`,
      'flex items-center gap-1 rounded-md px-1.5 py-[3px] text-[13px] leading-5 text-base-content/85 transition hover:bg-base-200/70',
      { gender: popGender, on: '!bg-base-200 font-semibold !text-base-content' });
    const card = r => `<div class="overflow-hidden rounded-lg border ${r.key === group ? 'border-base-content/30' : 'border-base-200'}">
        ${opt(r, `<span class="shrink-0 font-semibold">Regional ${r.num}</span><span class="truncate text-xs text-base-content/55">${esc(r.host)}</span>`,
          'flex items-baseline gap-1.5 border-b border-base-200 bg-base-200/60 px-2 py-1 text-[13px] text-base-content transition hover:bg-base-300/70',
          { gender: popGender, on: '!bg-base-300' })}
        <div class="p-0.5">${r.sectionals.map(sect).join('')}</div>
      </div>`;
    const cards = t.regionals.map(card);
    if (t.other.length) {
      cards.push(`<div class="overflow-hidden rounded-lg border border-base-200">
        <p class="border-b border-base-200 bg-base-200/40 px-2 py-1 text-[13px] font-semibold text-base-content/60">Other Sectionals</p>
        <div class="p-0.5">${t.other.map(sect).join('')}</div></div>`);
    }
    popBody.innerHTML = `${stateTile}<div class="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">${cards.join('')}</div>`;
    popFoot.hidden = !allMeets(t).some(m => !m.posted);
  };

  // Find your school: each matching school's playoff path (Sectional ->
  // Regional -> State), then meets whose number or host matches.
  // The popover's gender (its Boys | Girls switch).
  const renderSearch = q => {
    popFoot.hidden = true;
    const genders = [popGender].filter(g => tourney(g));
    if (!genders.length) { popBody.innerHTML = ''; return; }
    const both = genders.length > 1;
    const tag = g => (both ? ` <span class="font-normal text-base-content/60">· ${g}</span>` : '');
    const ql = q.toLowerCase();
    const rank = (a, b) => {
      const A = schoolName(a).toLowerCase(), B = schoolName(b).toLowerCase();
      return (B.startsWith(ql) - A.startsWith(ql)) || A.localeCompare(B);
    };
    const hits = genders.flatMap(g => {
      const entered = new Set(allMeets(tourney(g)).flatMap(m => m.schools));
      return [...entered].filter(i => schoolName(i).toLowerCase().includes(ql)).map(i => ({ g, s: i }));
    }).sort((a, b) => rank(a.s, b.s) || a.g.localeCompare(b.g)).slice(0, 6);
    const ROUND = { Sectional: 'text-base-content/45', Regional: 'text-primary/70', State: 'text-primary' };
    const step = (p, s, g) => {
      const head = `<span class="block text-[10px] font-semibold uppercase tracking-wider ${p.status === 'go' ? ROUND[p.round] : 'text-base-content/30'}">${p.round}</span>`;
      if (p.status !== 'go') {
        const where = p.m && p.round !== 'State' ? `${esc(short(p.m))} · ` : '';
        return `<div role="option" aria-disabled="true" class="min-w-0 flex-1 cursor-default rounded-md border border-base-200 px-2 py-1 text-[13px] text-base-content/35">${head}<span class="block truncate">${where}${esc(p.status)}</span></div>`;
      }
      const host = hosted(p.m, schoolName(s)) ? '<span class="ml-1 rounded bg-base-200 px-1 align-middle text-[9px] font-bold uppercase tracking-wide text-base-content/60">Host</span>' : '';
      return opt(p.m, `${head}<span class="block truncate font-medium">${esc(short(p.m))}${host}</span>`,
        'min-w-0 flex-1 rounded-md border border-base-200 px-2 py-1 text-[13px] text-base-content transition hover:border-base-content/30 hover:bg-base-200/60',
        { on: '!border-base-content/40 !bg-base-200', school: schoolId(s), gender: g });
    };
    // Bold arrows between the rounds (pointing down on phones, where the
    // rounds stack).
    const arrow = '<svg class="h-4 w-4 shrink-0 rotate-90 self-center text-base-content/60 sm:rotate-0" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 10h12m-4.5-4.5L15.5 10 11 14.5"/></svg>';
    const blocks = hits.map(({ g, s }) => `<div class="rounded-lg bg-base-200/40 p-1.5">
        <p class="mb-1 px-1 text-[13px] font-semibold text-base-content">${esc(schoolName(s))}${tag(g)}</p>
        <div class="flex flex-col gap-1 sm:flex-row">${playoffPath(tourney(g), s).map(p => step(p, s, g)).join(arrow)}</div>
      </div>`);
    const meetHits = genders.flatMap(g => allMeets(tourney(g)).map(m => ({ g, m })))
      .filter(({ m }) => `${full(m)} ${m.type}`.toLowerCase().includes(ql)).slice(0, 8);
    const label = text => `<p class="mb-1 px-1 text-[10px] font-semibold uppercase tracking-wider text-base-content/50">${text}</p>`;
    const parts = [];
    if (blocks.length) parts.push(`${label('Schools')}<div class="space-y-1.5">${blocks.join('')}</div>`);
    if (meetHits.length) {
      parts.push(`<div class="${blocks.length ? 'mt-3' : ''}">${label('Meets')}<div class="grid gap-0.5 sm:grid-cols-2">${meetHits.map(({ g, m }) =>
        opt(m, `<span class="truncate">${both ? `${g} ` : ''}${esc(full(m))}</span>`, 'flex rounded-md px-1.5 py-1 text-[13px] text-base-content/85 transition hover:bg-base-200/70',
          { on: '!bg-base-200 font-semibold !text-base-content', gender: g })).join('')}</div></div>`);
    }
    popBody.innerHTML = parts.join('') || `<p class="px-2 py-3 text-sm text-base-content/55">No schools or meets match “${esc(q)}”.</p>`;
  };

  // The popover's Boys | Girls switch: which gender's meets it lists (and
  // searches); it opens on the page's gender, Boys on the landing.
  let popGender = 'Boys';
  const paintPopGender = () => popGenderBtns.forEach(b => setSeg(b, b.dataset.popGender === popGender));
  popGenderBtns.forEach(b => b.addEventListener('click', () => {
    popGender = b.dataset.popGender;
    paintPopGender();
    render();
    search.focus();
  }));
  const render = () => {
    const q = search.value.trim();
    if (q) renderSearch(q); else renderBrowse();
    setActive(q ? 0 : -1);
  };
  const openPop = () => {
    if (!popover.hidden) return;
    popGender = state.gender || 'Boys';
    paintPopGender();
    popover.hidden = false;
    meetBtn.setAttribute('aria-expanded', 'true');
    search.value = '';
    render();
    search.focus();
    popBody.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  };
  const closePop = refocus => {
    if (popover.hidden) return;
    popover.hidden = true;
    meetBtn.setAttribute('aria-expanded', 'false');
    search.removeAttribute('aria-activedescendant');
    search.value = '';
    if (refocus) meetBtn.focus();
  };
  const pick = el => {
    if (!el) return;
    state.school = el.dataset.school ? Number(el.dataset.school) : null;
    if (el.dataset.gender) state.gender = el.dataset.gender;
    state.meet = el.dataset.key;
    closePop(true);
    load();
  };

  meetBtn.addEventListener('click', () => (popover.hidden ? openPop() : closePop(true)));
  document.getElementById('meet-pop-close')?.addEventListener('click', () => closePop(true));
  search.addEventListener('input', render);
  search.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive(active + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); if (active > 0) setActive(active - 1); }
    else if (e.key === 'Enter') { e.preventDefault(); pick(options()[active] || (search.value.trim() ? options()[0] : null)); }
    else if (e.key === 'Escape') { e.preventDefault(); closePop(true); }
  });
  popBody.addEventListener('mousedown', e => e.preventDefault());   // keep focus in the search box
  popBody.addEventListener('click', e => {
    pick(e.target.closest('[data-opt]'));
  });
  document.addEventListener('mousedown', e => { if (!controls.contains(e.target)) closePop(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !popover.hidden) closePop(true); });

  // ---- YEAR, GENDER, the title, feeder pills.
  const changeYear = async y => {
    if (!y || y === state.year) return;
    state.year = y;
    await loadMenu(y);
    if (!popover.hidden) render();   // an open popover lists the new season's meets
    load();
  };
  yearBtns.forEach(b => b.addEventListener('click', () => changeYear(Number(b.dataset.year))));
  yearSel?.addEventListener('change', () => changeYear(Number(yearSel.value)));
  document.getElementById('meets-home')?.addEventListener('click', e => {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    Object.assign(state, { year: null, gender: null, meet: null, event: null, school: null });
    load();
  });
  view.addEventListener('click', e => {
    // A State card's "Regional & sectional champions": its pop-up.
    const champs = e.target.closest('[data-open-champs]');
    if (champs) { document.getElementById(champs.dataset.openChamps)?.showModal(); return; }
    const open = e.target.closest('[data-open-meet]');
    if (open && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
      e.preventDefault();
      open.closest('dialog')?.close();
      state.gender = open.dataset.gender;
      state.meet = open.dataset.openMeet;
      state.school = null;
      load();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }
    const link = e.target.closest('[data-meet-link]');
    if (link && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
      e.preventDefault();
      if (link.dataset.meetLink !== state.meet) { state.meet = link.dataset.meetLink; load(); }
      return;
    }
    const pill = e.target.closest('.mr-feed-pill');
    if (!pill) return;
    const row = pill.closest('.mr-row');
    state.meet = pill.dataset.feeder;
    load({ flash: { athlete: row?.dataset.athlete, school: row?.dataset.school } });
  });

  // ---- Back and Forward.
  window.addEventListener('popstate', async () => {
    fromUrl();
    await loadMenu(state.year);
    load({ push: false });
  });

  // ---- First load: the server rendered the meet; show the event and the
  // school from the address, and write out the full address.
  (async () => {
    await loadMenu(state.year);
    if (state.school && !enteredThisSeason(state.school)) state.school = null;
    state.event = initEvents(state.event) || null;
    paintControls();
    paintSchool();
    initStandings();
    history.replaceState(null, '', pageUrl());
  })();
});
