/* Percentiles -- one table: Boys/Girls, and one Grade filter.
 *
 * Every event at four percentiles, all seasons pooled, labeled Top 75% /
 * Top 50% / Top 25% / Top 5% (the 25th, 50th, 75th and 95th percentiles). The 75th sits about at
 * the Regional qualifying line and the 95th at the State line (average 4th
 * place at Sectionals and 3rd at Regionals -- 6th in 2026 -- land at the 76th
 * and 94th in the median event, 2023-2026). The page no longer labels that --
 * the table stays plain marks -- but it is why these four percentiles.
 *
 * Gender, then one Grade filter -- tabs: All or one grade. A meet-type
 * filter was dropped: Sectional matched the full pool and grade x meet ran
 * thin. A cell with fewer than 30 marks still shows a dash as a backstop, and
 * relays drop out in grade views (they have no grade).
 *
 * State lives in the URL (genders, grade_levels).
 */

document.addEventListener('DOMContentLoaded', () => {
  const $ = id => document.getElementById(id);
  const groups = { gender: $('gender-group'), view: $('grade-group') };
  const genderTitle = $('gender-title');
  const scope = $('scope');
  const table = $('pct-table');
  const body = $('pct-body');
  const resultsError = $('results-error');
  const resultsErrorMessage = $('results-error-message');

  const PCTS = [25, 50, 75, 95];
  const MIN_MARKS = 30;
  // Grade tabs say Fr/So/Jr/Sr on phones so all five fit on one line.
  const short = (s, l) => `<span class="sm:hidden">${s}</span><span class="hidden sm:inline">${l}</span>`;
  const OPTIONS = {
    gender: [['Boys', 'Boys'], ['Girls', 'Girls']],
    view: [['', 'All'], ['grade:FR', short('Fr', 'Freshmen')], ['grade:SO', short('So', 'Sophomores')],
           ['grade:JR', short('Jr', 'Juniors')], ['grade:SR', short('Sr', 'Seniors')]],
  };
  const DEFAULTS = { gender: 'Boys', view: '' };
  const GRADE_NAMES = { FR: 'Freshmen', SO: 'Sophomores', JR: 'Juniors', SR: 'Seniors' };
  const EVENTS = [
    ['100 Meters', '100m'], ['200 Meters', '200m'], ['400 Meters', '400m'], ['800 Meters', '800m'],
    ['1600 Meters', '1600m'], ['3200 Meters', '3200m'],
    ['SHORT_HURDLES', null], ['300 Hurdles', '300m Hurdles'],
    ['High Jump', 'High Jump'], ['Long Jump', 'Long Jump'], ['Pole Vault', 'Pole Vault'],
    ['Shot Put', 'Shot Put'], ['Discus', 'Discus'],
    ['4 x 100 Relay', '4x100'], ['4 x 400 Relay', '4x400'], ['4 x 800 Relay', '4x800'],
  ];
  // One band on top -- "Event" and the column labels -- then every event in
  // order: track, field, relays, with no band of their own (bands for Field
  // and Relays repeated the labels and broke the table up). Relays come last,
  // so in grade views (no relays) they just drop off the end. Marks are one
  // even gray; event names stay dark.
  // Every column reads the same way: this mark puts you in the top X%.
  const COLUMN_LABELS = { 25: 'Top 75%', 50: 'Top 50%', 75: 'Top 25%', 95: 'Top 5%' };
  const band = name => `<tr class="bg-base-200/50">
      <th scope="colgroup" class="!py-2 text-[11px] font-bold uppercase tracking-wider text-base-content/70 sm:!py-2.5 sm:text-xs">${TI.esc(name)}</th>
      ${PCTS.map(p => `<th scope="col" class="!py-2 whitespace-nowrap text-right text-[11px] font-medium text-base-content/60 sm:text-sm">${COLUMN_LABELS[p]}</th>`).join('')}
    </tr>`;
  const SHORT_HURDLES = { Boys: ['110 Hurdles', '110m Hurdles'], Girls: ['100 Hurdles', '100m Hurdles'] };
  // Phones show shorter hurdle names so the four marks fit in full beside
  // them. The spreadsheet keeps the long ones. Relays are "4x100" everywhere.
  const PHONE_NAMES = {
    '110m Hurdles': '110m H', '100m Hurdles': '100m H', '300m Hurdles': '300m H',
  };
  // Event names come from the API: escaped (TI.esc) before they go into HTML.
  const eventName = name => PHONE_NAMES[name]
    ? `<span class="sm:hidden">${TI.esc(PHONE_NAMES[name])}</span><span class="hidden sm:inline">${TI.esc(name)}</span>`
    : TI.esc(name);

  const state = { ...DEFAULTS, years: '', controller: null, exportRows: [] };

  // ---- URL in -------------------------------------------------------------
  const params = new URLSearchParams(location.search);
  const first = key => (params.get(key) || '').split(',').map(s => s.trim()).filter(Boolean)[0] || '';
  if (first('genders') === 'Girls') state.gender = 'Girls';
  const urlView = `grade:${first('grade_levels').toUpperCase()}`;
  if (OPTIONS.view.some(([v]) => v === urlView)) state.view = urlView;
  const viewKind = () => state.view.split(':')[0];
  const viewValue = () => state.view.split(':')[1] || '';

  // ---- Helpers ------------------------------------------------------------
  const esc = TI.esc;
  // Field marks arrive as text (5-6.66, or 5' 6.66" from an older cache);
  // print them in the site's one mark format (TI.formatMark: 5-6.66). Times
  // pass through.
  const formatMark = text => {
    const m = /^(\d+)(?:'\s*|-)(\d+(?:\.\d+)?)"?$/.exec(String(text || '').trim());
    if (!m) return text || '—';
    return TI.formatMark(Number(m[1]) * 12 + Number(m[2]), true);
  };

  // ---- Grade tabs and Boys/Girls switch (the Meets page's tab style) -------
  const paint = key => {
    groups[key].querySelectorAll('button').forEach(btn => {
      const on = btn.dataset.value === state[key];
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.className = 'shrink-0 whitespace-nowrap rounded-md px-3 py-1 text-sm transition sm:px-3.5 focus-visible:outline-2 focus-visible:outline-primary '
        + (on ? 'bg-white font-semibold text-primary shadow-sm' : 'font-medium text-base-content/60 hover:text-base-content');
    });
  };
  Object.entries(OPTIONS).forEach(([key, options]) => {
    groups[key].innerHTML = options.map(([value, label]) =>
      `<button type="button" data-value="${TI.esc(value)}">${TI.esc(label)}</button>`).join('');
    groups[key].addEventListener('click', e => {
      const btn = e.target.closest('button');
      if (!btn || btn.dataset.value === state[key]) return;
      state[key] = btn.dataset.value;
      paint(key);
      refresh();
    });
    paint(key);
  });

  $('print-btn').addEventListener('click', () => window.print());

  // Spreadsheet export: the table as it stands, as a CSV that Excel, Numbers
  // and Google Sheets open directly -- the caption on top ("Boys · All grades
  // · Postseason marks · 2023-2026"), a blank line, then the same columns as
  // the page: Event and the four Top X% columns. Thin cells export blank.
  $('export-btn').addEventListener('click', () => {
    const cell = v => {
      const s = String(v ?? '');
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const caption = [`${genderTitle.textContent}, ${scope.textContent}`];
    const head = ['Event', ...PCTS.map(p => COLUMN_LABELS[p])];
    const csv = [caption, [], head, ...state.exportRows].map(r => r.map(cell).join(',')).join('\r\n');
    const grade = viewKind() === 'grade' ? GRADE_NAMES[viewValue()] : 'All grades';
    const name = `track-insights-percentiles-${state.gender}-${grade}`.toLowerCase().replace(/\s+/g, '-');
    // The BOM tells Excel the file is UTF-8 (for the en dash and inch marks).
    const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: `${name}.csv` });
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });

  // ---- Data ---------------------------------------------------------------
  const shareQuery = () => {
    const q = new URLSearchParams();
    if (state.gender !== 'Boys') q.set('genders', state.gender);
    if (viewKind() === 'grade') q.set('grade_levels', viewValue());
    return q;
  };

  const renderTitle = () => {
    // The table's caption: what it shows (gender and grade), then in gray
    // what was counted -- postseason marks only (so "Top 25%" is of
    // postseason athletes) -- and the seasons. It also heads a printout.
    const view = viewKind() === 'grade' ? GRADE_NAMES[viewValue()] : 'All grades';
    genderTitle.textContent = `${state.gender}, ${view.toLowerCase()}`;
    scope.textContent = state.years ? `Postseason marks, ${state.years}` : 'Postseason marks';
  };

  // Quick clicks through the tabs make one request, not one per click.
  const loadSoon = TI.debounce(() => load(), 80);
  const refresh = () => {
    renderTitle();
    const q = shareQuery().toString();
    history.replaceState(null, '', q ? `${location.pathname}?${q}` : location.pathname);
    loadSoon();
  };

  const load = async () => {
    if (state.controller) state.controller.abort();
    state.controller = new AbortController();
    const q = shareQuery();
    q.set('genders', state.gender);
    q.set('percentiles', PCTS.join(','));
    resultsError.classList.add('hidden');
    table.classList.add('opacity-50');
    try {
      // A newer request aborts this one (AbortController above).
      const payload = await TI.fetchJSON(`/api/percentiles?${q}`, { signal: state.controller.signal });
      render(payload.rows || []);
    } catch (err) {
      if (err.name === 'AbortError') return;
      resultsErrorMessage.textContent = err.message;
      resultsError.classList.remove('hidden');
    } finally {
      table.classList.remove('opacity-50');
    }
  };

  // ---- Table --------------------------------------------------------------
  const td = (inner, title = '') =>
    `<td class="whitespace-nowrap text-right text-base-content/65"${title ? ` title="${esc(title)}"` : ''}>${inner}</td>`;
  const dash = '<span class="text-base-content/25">—</span>';

  const skeleton = () => {
    body.innerHTML = band('Event') + EVENTS.map(() => `<tr><td><span class="block h-3.5 w-24 animate-pulse rounded bg-base-200"></span></td>
      ${PCTS.map(() => td('<span class="ml-auto block h-3.5 w-12 animate-pulse rounded bg-base-200"></span>')).join('')}</tr>`).join('');
  };

  const render = rows => {
    const byEvent = {};
    rows.filter(r => r.Gender === state.gender).forEach(r => { byEvent[r.Event] = r; });
    state.exportRows = [];
    body.innerHTML = EVENTS.map(([key, label]) => {
      const [event, name] = key === 'SHORT_HURDLES' ? SHORT_HURDLES[state.gender] : [key, label];
      if (viewKind() === 'grade' && event.includes('Relay')) return '';   // relays have no grade
      const row = byEvent[event];
      const n = row ? row.sample_count || 0 : 0;
      const why = n < MIN_MARKS ? (n ? `Only ${n} marks — too few to report` : 'No marks') : '';
      const cells = PCTS.map(p => why ? td(dash, why) : td(esc(formatMark(row[String(p)])))).join('');
      state.exportRows.push([name, ...PCTS.map(p => (why ? '' : formatMark(row[String(p)])))]);
      const group = key === '100 Meters' ? band('Event') : '';
      return `${group}<tr class="hover:bg-base-200/60">
        <td class="truncate font-medium ${why ? 'text-base-content/40' : 'text-base-content'}">${eventName(name)}</td>${cells}</tr>`;
    }).join('');
  };

  // ---- Start --------------------------------------------------------------
  skeleton();
  refresh();
  // The seasons in the caption ("2023–2026") are a nicety: if they fail to
  // load, the caption just leaves them out and the table is unaffected.
  TI.fetchJSON('/api/percentiles/options').then(options => {
    const ys = (options.years || []).map(Number).sort();
    if (ys.length) state.years = ys.length > 1 ? `${ys[0]}–${ys[ys.length - 1]}` : `${ys[0]}`;
    renderTitle();
  }).catch(() => { /* caption without seasons; see above */ });
});
