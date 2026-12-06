/* Percentiles -- one table: Boys/Girls, and one Grade filter.
 *
 * Every event at four percentiles, all seasons pooled, labeled Top 75% /
 * Top 50% / Top 25% / Top 5% (the 25th, 50th, 75th and 95th percentiles). The 75th sits about at
 * the Regional qualifying line and the 95th at the State line (average 4th
 * place at Sectionals and 3rd at Regionals -- 6th in 2026 -- land at the 76th
 * and 94th in the median event, 2023-2026). The page no longer labels that --
 * the table stays plain marks -- but it is why these four percentiles.
 *
 * Gender, then one Grade dropdown (All grades or one grade). A meet-type
 * filter was dropped: Sectional matched the full pool and grade x meet ran
 * thin. A cell with fewer than 30 marks still shows a dash as a backstop, and
 * relays drop out in grade views (they have no grade).
 *
 * State lives in the URL (genders, grade_levels).
 */

document.addEventListener('DOMContentLoaded', () => {
  const $ = id => document.getElementById(id);
  const groups = { gender: $('gender-group') };
  const viewSelect = $('view-select');
  const genderTitle = $('gender-title');
  const scope = $('scope');
  const table = $('pct-table');
  const body = $('pct-body');
  const resultsError = $('results-error');
  const resultsErrorMessage = $('results-error-message');

  const PCTS = [25, 50, 75, 95];
  const MIN_MARKS = 30;
  const OPTIONS = {
    gender: [['Boys', 'Boys'], ['Girls', 'Girls']],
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
  // Each section opens with a band: its name and the column labels. Relays
  // come last, so in grade views (no relays) the section just drops off the end.
  const GROUP_STARTS = { '100 Meters': 'Track', 'High Jump': 'Field', '4 x 100 Relay': 'Relays' };
  // Every column reads the same way: this mark puts you in the top X%.
  const COLUMN_LABELS = { 25: 'Top 75%', 50: 'Top 50%', 75: 'Top 25%', 95: 'Top 5%' };
  const band = name => `<tr class="bg-base-200/50">
      <th scope="colgroup" class="!py-2 text-[11px] font-bold uppercase tracking-wider text-base-content/70">${name}</th>
      ${PCTS.map(p => `<th scope="col" class="!py-2 whitespace-nowrap text-right text-[11px] font-medium text-base-content/60 sm:text-xs">${COLUMN_LABELS[p]}</th>`).join('')}
    </tr>`;
  const SHORT_HURDLES = { Boys: ['110 Hurdles', '110m Hurdles'], Girls: ['100 Hurdles', '100m Hurdles'] };
  // Phones show shorter hurdle names so the four marks fit in full beside
  // them. The spreadsheet keeps the long ones. Relays are "4x100" everywhere:
  // the Relays band (and the spreadsheet's Section column) already says so.
  const PHONE_NAMES = {
    '110m Hurdles': '110m H', '100m Hurdles': '100m H', '300m Hurdles': '300m H',
  };
  const eventName = name => PHONE_NAMES[name]
    ? `<span class="sm:hidden">${PHONE_NAMES[name]}</span><span class="hidden sm:inline">${name}</span>`
    : name;

  const state = { ...DEFAULTS, years: '', controller: null, timer: null, exportRows: [] };

  // ---- URL in -------------------------------------------------------------
  const params = new URLSearchParams(location.search);
  const first = key => (params.get(key) || '').split(',').map(s => s.trim()).filter(Boolean)[0] || '';
  if (first('genders') === 'Girls') state.gender = 'Girls';
  const urlView = `grade:${first('grade_levels').toUpperCase()}`;
  if ([...viewSelect.options].some(o => o.value === urlView)) state.view = urlView;
  const viewKind = () => state.view.split(':')[0];
  const viewValue = () => state.view.split(':')[1] || '';

  // ---- Helpers ------------------------------------------------------------
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  // Field marks arrive interpolated (5' 6.66"); show them to the quarter inch
  // the way the rest of the site writes marks (5'6.75"). Times pass through.
  const formatMark = text => {
    const m = /^(\d+)'\s*(\d+(?:\.\d+)?)"$/.exec(String(text || '').trim());
    if (!m) return text || '—';
    const q = Math.round((Number(m[1]) * 12 + Number(m[2])) * 4) / 4;
    const ft = Math.floor(q / 12);
    return `${ft}'${+(q - ft * 12).toFixed(2)}"`;
  };

  // ---- Gender switch, in the table's title (the site's Boys/Girls switch) ---
  const paint = key => {
    groups[key].querySelectorAll('button').forEach(btn => {
      const on = btn.dataset.value === state[key];
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.className = 'rounded-md px-3.5 py-1 text-sm transition focus-visible:outline-2 focus-visible:outline-primary '
        + (on ? 'bg-white font-semibold text-primary shadow-sm' : 'font-medium text-base-content/60 hover:text-base-content');
    });
  };
  Object.entries(OPTIONS).forEach(([key, options]) => {
    groups[key].innerHTML = options.map(([value, label]) =>
      `<button type="button" data-value="${value}">${label}</button>`).join('');
    groups[key].addEventListener('click', e => {
      const btn = e.target.closest('button');
      if (!btn || btn.dataset.value === state[key]) return;
      state[key] = btn.dataset.value;
      paint(key);
      refresh();
    });
    paint(key);
  });

  viewSelect.value = state.view;
  viewSelect.addEventListener('change', () => {
    state.view = viewSelect.value;
    refresh();
  });

  $('print-btn').addEventListener('click', () => window.print());

  // Spreadsheet export: the table as it stands (gender, grade) as a CSV that
  // Excel, Numbers and Google Sheets open directly. Thin cells export blank.
  $('export-btn').addEventListener('click', () => {
    const cell = v => {
      const s = String(v ?? '');
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const head = ['Section', 'Event', ...PCTS.map(p => COLUMN_LABELS[p]), 'Marks counted'];
    const csv = [head, ...state.exportRows].map(r => r.map(cell).join(',')).join('\r\n');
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
    // The dropdown already names the grade; the scope says what was counted:
    // postseason marks only (so "Top 25%" is of postseason athletes), and the
    // seasons. Printing hides the controls, so the printed title names gender
    // and grade.
    const view = viewKind() === 'grade' ? GRADE_NAMES[viewValue()] : 'All grades';
    genderTitle.textContent = `${state.gender} · ${view} · `;
    scope.textContent = state.years ? `Postseason marks · ${state.years}` : 'Postseason marks';
  };

  const refresh = () => {
    renderTitle();
    const q = shareQuery().toString();
    history.replaceState(null, '', q ? `${location.pathname}?${q}` : location.pathname);
    clearTimeout(state.timer);
    state.timer = setTimeout(load, 80);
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
      const res = await fetch(`/api/percentiles?${q}`, { signal: state.controller.signal });
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(payload.error || `Request failed (${res.status})`);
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
    `<td class="whitespace-nowrap text-right text-base-content/80"${title ? ` title="${esc(title)}"` : ''}>${inner}</td>`;
  const dash = '<span class="text-base-content/25">—</span>';

  const skeleton = () => {
    body.innerHTML = band('Track') + EVENTS.map(() => `<tr><td><span class="block h-3.5 w-24 animate-pulse rounded bg-base-200"></span></td>
      ${PCTS.map(() => td('<span class="ml-auto block h-3.5 w-12 animate-pulse rounded bg-base-200"></span>')).join('')}</tr>`).join('');
  };

  const render = rows => {
    const byEvent = {};
    rows.filter(r => r.Gender === state.gender).forEach(r => { byEvent[r.Event] = r; });
    state.exportRows = [];
    let section = '';
    body.innerHTML = EVENTS.map(([key, label]) => {
      if (GROUP_STARTS[key]) section = GROUP_STARTS[key];
      const [event, name] = key === 'SHORT_HURDLES' ? SHORT_HURDLES[state.gender] : [key, label];
      if (viewKind() === 'grade' && event.includes('Relay')) return '';   // relays have no grade
      const row = byEvent[event];
      const n = row ? row.sample_count || 0 : 0;
      const why = n < MIN_MARKS ? (n ? `Only ${n} marks — too few to report` : 'No marks') : '';
      const cells = PCTS.map(p => why ? td(dash, why) : td(esc(formatMark(row[String(p)])))).join('');
      state.exportRows.push([section, name, ...PCTS.map(p => (why ? '' : formatMark(row[String(p)]))), n]);
      const group = GROUP_STARTS[key] ? band(GROUP_STARTS[key]) : '';
      return `${group}<tr class="hover:bg-primary/5">
        <td class="truncate font-medium ${why ? 'text-base-content/40' : 'text-base-content'}">${eventName(name)}</td>${cells}</tr>`;
    }).join('');
  };

  // ---- Start --------------------------------------------------------------
  skeleton();
  refresh();
  fetch('/api/percentiles/options').then(r => r.json()).then(options => {
    const ys = (options.years || []).map(Number).sort();
    if (ys.length) state.years = ys.length > 1 ? `${ys[0]}–${ys[ys.length - 1]}` : `${ys[0]}`;
    renderTitle();
  }).catch(() => {});
});
