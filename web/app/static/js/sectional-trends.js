/* Sectional Event Trends.
 *
 * One event, one gender: each season's typical Sectional mark (the median) and
 * the state's 8th-best Sectional mark, as a chart and a table.
 *
 *  - Lines are straight between seasons: there are only a few seasons, and a
 *    smoothed curve invented values between them.
 *  - Better is always up: times are plotted with faster higher, so a line going
 *    up always means marks improved, for running and field events alike.
 *  - Only the selected gender's hurdles are offered (Boys 110m, Girls 100m);
 *    switching gender swaps one for the other.
 *  - A newer choice cancels the request still in flight, so a slow answer can
 *    never overwrite a newer one. Errors show in the card.
 *  - The choice lives in the URL (?gender=&event=), so a view can be shared.
 */
document.addEventListener('DOMContentLoaded', () => {
  const $ = (id) => document.getElementById(id);
  const genderGroup = $('gender-group');
  const eventSelect = $('event-select');
  const title = $('results-title');
  const errorBox = $('results-error');
  const loading = $('results-loading');
  const content = $('results-content');
  const tbody = $('results-body');

  const GROUPS = [
    ['Sprints & Distance', ['100 Meters', '200 Meters', '400 Meters', '800 Meters', '1600 Meters', '3200 Meters']],
    ['Hurdles', ['100 Hurdles', '110 Hurdles', '300 Hurdles']],
    ['Field', ['High Jump', 'Long Jump', 'Pole Vault', 'Shot Put', 'Discus']],
  ];
  const ONLY_FOR = { '100 Hurdles': 'Girls', '110 Hurdles': 'Boys' };
  const COUNTERPART = { '100 Hurdles': '110 Hurdles', '110 Hurdles': '100 Hurdles' };
  // Short names, as on the Percentiles page.
  const label = (event) => event.replace(' Meters', 'm').replace(/^(\d+) Hurdles$/, '$1m Hurdles');

  const params = new URLSearchParams(window.location.search);
  const state = {
    gender: params.get('gender') === 'Girls' ? 'Girls' : 'Boys',
    event: params.get('event') || '100 Meters',
    events: [],
    controller: null,
    chart: null,
  };

  const offered = () => state.events.filter((e) => !ONLY_FOR[e] || ONLY_FOR[e] === state.gender);

  function paintGenders() {
    genderGroup.innerHTML = '';
    ['Boys', 'Girls'].forEach((g) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = g;
      btn.setAttribute('aria-pressed', String(g === state.gender));
      btn.className = 'shrink-0 whitespace-nowrap rounded-md px-3.5 py-1 text-sm transition '
        + (g === state.gender ? 'bg-white font-semibold text-primary shadow-sm' : 'font-medium text-base-content/60 hover:text-base-content');
      btn.addEventListener('click', () => {
        if (g === state.gender) return;
        state.gender = g;
        if (ONLY_FOR[state.event] && ONLY_FOR[state.event] !== g) state.event = COUNTERPART[state.event];
        paintGenders();
        paintEvents();
        load();
      });
      genderGroup.appendChild(btn);
    });
  }

  function paintEvents() {
    const available = new Set(offered());
    if (!available.has(state.event)) state.event = available.has('100 Meters') ? '100 Meters' : [...available][0];
    eventSelect.innerHTML = '';
    GROUPS.forEach(([groupName, names]) => {
      const group = document.createElement('optgroup');
      group.label = groupName;
      names.filter((n) => available.has(n)).forEach((n) => {
        const option = new Option(label(n), n, false, n === state.event);
        group.appendChild(option);
      });
      if (group.children.length) eventSelect.appendChild(group);
    });
  }

  eventSelect.addEventListener('change', () => {
    state.event = eventSelect.value;
    load();
  });

  function show(part) {
    loading.classList.toggle('hidden', part !== 'loading');
    content.classList.toggle('hidden', part !== 'content');
    errorBox.classList.toggle('hidden', part !== 'error');
  }

  async function load() {
    const query = new URLSearchParams({ gender: state.gender, event: state.event });
    history.replaceState(null, '', `${window.location.pathname}?${query}`);
    title.textContent = `${state.gender} ${label(state.event)}`;
    if (state.controller) state.controller.abort();
    state.controller = new AbortController();
    show('loading');
    try {
      const data = await TI.fetchJSON(`/api/sectional-trends?${query}`, { signal: state.controller.signal });
      if (!data.rows || !data.rows.length) {
        errorBox.textContent = 'No Sectional results for this event yet.';
        show('error');
        return;
      }
      render(data);
      show('content');
    } catch (error) {
      if (error.name === 'AbortError') return;
      errorBox.textContent = error.message;
      show('error');
    }
  }

  function render(data) {
    const field = data.event_type === 'Field';
    const fmt = (v) => TI.formatMark(v, field);
    // The change from the season before, signed so + is always "better".
    const change = (now, before) => {
      if (now == null || before == null) return '';
      const better = field ? now - before : before - now;
      if (Math.abs(better) < (field ? 0.1 : 0.005)) return '';
      const size = field ? fmt(Math.abs(better)) : Math.abs(better).toFixed(2);
      const words = field ? (better > 0 ? 'farther' : 'shorter') : (better > 0 ? 'faster' : 'slower');
      return ` <span class="ml-1 text-xs text-base-content/45" title="${words} than the season before">${better > 0 ? '+' : '−'}${TI.esc(size)}</span>`;
    };

    tbody.innerHTML = '';
    let prev = null;
    data.rows.forEach((row) => {
      const gap = row.median_raw && row.cutoff_raw
        ? `${(Math.abs(row.cutoff_raw - row.median_raw) / row.median_raw * 100).toFixed(1)}%` : '—';
      const tr = document.createElement('tr');
      tr.innerHTML = `<td class="font-medium">${TI.esc(row.season)}</td>`
        + `<td>${TI.esc(fmt(row.median_raw))}${change(row.median_raw, prev && prev.median_raw)}</td>`
        + `<td>${TI.esc(fmt(row.cutoff_raw))}${change(row.cutoff_raw, prev && prev.cutoff_raw)}</td>`
        + `<td>${TI.esc(gap)}</td>`;
      tbody.appendChild(tr);
      prev = row;
    });

    const styles = getComputedStyle(document.documentElement);
    const crimson = styles.getPropertyValue('--color-primary').trim() || '#8c0327';
    const blue = styles.getPropertyValue('--color-boys').trim() || '#2563eb';
    const line = (name, values, color) => ({
      label: name, data: values, borderColor: color, backgroundColor: color,
      tension: 0, borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, fill: false,
    });
    if (state.chart) state.chart.destroy();
    state.chart = new Chart($('trends-chart'), {
      type: 'line',
      data: {
        labels: data.rows.map((r) => r.season),
        datasets: [
          line('Typical mark', data.rows.map((r) => r.median_raw), blue),
          line('8th-best', data.rows.map((r) => r.cutoff_raw), crimson),
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 300 },
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },  // the definitions above the chart name the lines
          tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmt(c.parsed.y)}` } },
        },
        scales: {
          x: { grid: { display: false } },
          y: {
            // Faster plots higher, so up always means better.
            reverse: !field,
            grace: '15%',
            title: { display: true, text: field ? 'Farther ↑' : 'Faster ↑' },
            ticks: { callback: (v) => fmt(v), maxTicksLimit: 6 },
          },
        },
      },
    });
  }

  TI.fetchJSON('/api/sectional-trends/options')
    .then((options) => {
      state.events = options.events || [];
      paintGenders();
      paintEvents();
      load();
    })
    .catch((error) => {
      errorBox.textContent = error.message;
      show('error');
    });
});
