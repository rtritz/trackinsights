/* Result detail page: the drawing half.
 *
 * The page shows one mark three ways -- where it would place at every
 * Sectional ("projections"), and its rank overall, among similar-size schools
 * and within a grade. This file draws them; athlete-result-detail.js loads the
 * data and fills in the summary, then calls in here. (A second page, the
 * hypothetical mark, used to share it; it was removed.)
 *
 * Exposed as window.ResultDetail. Loaded before the page script.
 */
(function () {
  'use strict';

  function buildTag(text) {
    const span = document.createElement('span');
    span.className = 'badge badge-outline rounded-full px-3 py-2 h-auto min-h-[2.25rem] whitespace-normal break-words text-left';
    span.textContent = text;
    return span;
  }

  function formatLabel(label) {
    return label.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  }

  function buildChevronIcon() {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('fill', 'currentColor');
    svg.setAttribute('aria-hidden', 'true');
    svg.classList.add('h-5', 'w-5', 'text-base-content/50', 'transition-transform', 'duration-200');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('fill-rule', 'evenodd');
    path.setAttribute('clip-rule', 'evenodd');
    path.setAttribute('d', 'M5.23 7.21a.75.75 0 011.06.02L10 11l3.71-3.77a.75.75 0 111.08 1.04l-4.25 4.32a.75.75 0 01-1.08 0L5.21 8.27a.75.75 0 01.02-1.06z');
    svg.appendChild(path);
    return svg;
  }

  /** The projections card's elements, by their shared ids. */
  function projectionElements() {
    const $ = (id) => document.getElementById(id);
    return {
      card: $('where-rank-card'), toggle: $('where-rank-toggle'), panel: $('where-rank-panel'),
      chevron: $('where-rank-chevron'), summary: $('where-rank-summary'), body: $('where-rank-table-body'),
      description: $('where-rank-description'),
    };
  }

  function collapse(el) {
    if (el.panel) el.panel.classList.add('hidden');
    if (el.toggle) el.toggle.setAttribute('aria-expanded', 'false');
    if (el.chevron) el.chevron.classList.remove('rotate-180');
  }

  /** Open/close the projections table from its summary row. */
  function wireProjectionsToggle() {
    const el = projectionElements();
    if (!el.toggle || !el.panel || !el.chevron) return;
    el.toggle.addEventListener('click', () => {
      const expanded = !el.panel.classList.toggle('hidden');
      el.toggle.setAttribute('aria-expanded', expanded.toString());
      el.chevron.classList.toggle('rotate-180', expanded);
    });
  }

  /**
   * Where the mark would place at every meet of its round.
   * options.highlightMeetId -- the meet the mark was set at (marked in the list)
   * options.isRelay         -- field sizes count relays, not athletes
   */
  function renderProjections(whereData, context = {}, options = {}) {
    const el = projectionElements();
    if (!el.card) return;
    if (!whereData || !Array.isArray(whereData.sectional_results) || !whereData.sectional_results.length) {
      el.card.classList.add('hidden');
      collapse(el);
      return;
    }
    el.card.classList.remove('hidden');

    const stageLabel = (context?.meet_type || 'Sectional').trim() || 'Sectional';
    const yearLabel = context?.year ? `${context.year}` : '';
    const combinedLabel = [yearLabel, stageLabel].filter(Boolean).join(' ').trim();
    const contextSuffix = combinedLabel ? ` (${combinedLabel})` : '';

    const heading = el.card.querySelector('h2');
    if (heading) heading.textContent = `${yearLabel ? `${yearLabel} ` : ''}${stageLabel} Projections`;
    const columnHeader = document.querySelector('#where-rank-table thead th[data-column="projection-location"]');
    if (columnHeader) columnHeader.textContent = stageLabel;
    collapse(el);

    const rows = [...whereData.sectional_results].sort((a, b) => {
      const aNum = Number(a?.meet_num);
      const bNum = Number(b?.meet_num);
      const aHas = Number.isFinite(aNum);
      const bHas = Number.isFinite(bNum);
      if (aHas && bHas && aNum !== bNum) return aNum - bNum;
      if (aHas && !bHas) return -1;
      if (!aHas && bHas) return 1;
      return (a?.sectional_name || '').localeCompare(b?.sectional_name || '');
    });

    const places = rows.map((r) => Number(r.projected_place)).filter((v) => Number.isFinite(v));
    const average = places.length ? places.reduce((s, v) => s + v, 0) / places.length : null;
    const meets = rows.length === 1 ? `1 ${stageLabel} meet` : `${rows.length} ${stageLabel}s`;
    if (el.summary) {
      el.summary.textContent = average != null
        ? `Average projected place ${average.toFixed(1)} across ${meets}${contextSuffix}`
        : `${meets}${contextSuffix}`;
    }
    if (el.description) {
      const base = `See how this performance would place at every ${stageLabel.toLowerCase()} statewide`;
      el.description.textContent = combinedLabel ? `${base} for ${combinedLabel}s.` : `${base}.`;
    }

    el.body.innerHTML = '';
    rows.forEach((row) => {
      const own = options.highlightMeetId != null && Number(row.meet_id) === options.highlightMeetId;
      const tr = document.createElement('tr');
      // The meet the mark was set at: the site's highlighted-row blush.
      tr.className = 'transition-colors duration-150 ' + (own ? 'bg-blush-200' : 'hover:bg-blush-50');
      const cell = (text) => {
        const td = document.createElement('td');
        td.className = 'text-sm sm:text-base' + (own ? ' font-semibold' : '');
        td.textContent = text;
        tr.appendChild(td);
      };
      cell(row.sectional_name || 'Sectional');
      cell(row.projected_place_label || TI.ordinal(row.projected_place));
      cell(row.field_size ? `${row.field_size} ${options.isRelay ? 'relays' : 'athletes'}` : '—');
      el.body.appendChild(tr);
    });
  }

  function criteriaEntries(key, criteria) {
    const entries = Object.entries(criteria || {});
    if (key !== 'like_schools') return entries;
    const order = ['enrollment', 'min_enrollment', 'max_enrollment'];
    return [
      ...order.filter((k) => k in criteria).map((k) => [k, criteria[k]]),
      ...entries.filter(([k]) => !order.includes(k)),
    ];
  }

  /**
   * The leaderboard under a ranking card: the top 10, with the mark's own row
   * added after a gap when it falls outside them, and "Show all".
   * options.isRelay   -- name column says "Relay Team"
   * options.showPlace -- a Place column (the meet place of each mark)
   */
  function leaderboard(entries, options = {}) {
    const LIMIT = 10;
    const columns = options.showPlace ? 5 : 4;
    const wrapper = document.createElement('div');
    wrapper.className = 'space-y-3';
    const scroll = document.createElement('div');
    scroll.className = 'overflow-x-auto';
    const table = document.createElement('table');
    table.className = 'table table-compact w-full text-sm sm:text-base';
    table.innerHTML = `<thead><tr class="ti-thead">
        <th class="w-16">Rank</th><th class="whitespace-nowrap">${options.isRelay ? 'Relay Team' : 'Athlete'}</th>
        <th class="whitespace-nowrap">School</th><th>Result</th>${options.showPlace ? '<th>Place</th>' : ''}</tr></thead>`;
    const tbody = document.createElement('tbody');
    const relayText = (text) => (text && options.isRelay ? text.replace(/\s+,/g, ',') : text);
    const targetIndex = entries.findIndex((e) => e.is_target);
    let showAll = entries.length <= LIMIT;

    const draw = () => {
      tbody.innerHTML = '';
      const rows = showAll ? [...entries] : entries.slice(0, LIMIT);
      if (!showAll && targetIndex >= LIMIT) rows.push({ _gap: true }, entries[targetIndex]);
      rows.forEach((entry) => {
        const tr = document.createElement('tr');
        if (entry._gap) {
          tr.className = 'border-t-2 border-dashed border-base-300';
          tr.innerHTML = `<td colspan="${columns}" class="text-center text-xs text-base-content/40 py-1">···</td>`;
          tbody.appendChild(tr);
          return;
        }
        tr.className = 'transition-colors duration-150 ' + (entry.is_target ? 'bg-blush-200 font-semibold' : 'hover:bg-blush-50');
        const cell = (text, extra = '') => {
          const td = document.createElement('td');
          td.className = `${extra} text-sm sm:text-base`.trim();
          td.textContent = text;
          tr.appendChild(td);
        };
        cell(entry.rank);
        cell(relayText(entry.name) || '—');
        cell(entry.school || '—', 'hidden sm:table-cell');
        cell(entry.result || '—');
        if (options.showPlace) cell(entry.place != null ? TI.ordinal(entry.place) : '—', 'hidden md:table-cell');
        tbody.appendChild(tr);
      });
    };
    draw();
    table.appendChild(tbody);
    scroll.appendChild(table);
    wrapper.appendChild(scroll);

    if (entries.length > LIMIT) {
      const button = TI.moreButton('');
      button.classList.add('mt-2');
      const label = () => TI.setMore(button, showAll ? 'Show fewer' : `Show all ${entries.length}`, showAll);
      label();
      button.addEventListener('click', () => { showAll = !showAll; draw(); label(); });
      wrapper.appendChild(button);
    }
    return wrapper;
  }

  /**
   * One collapsible card per ranking.
   * cards:   [{key, title, description}] in order
   * include: (key, data) => whether to show that card
   * options: passed to the leaderboard (isRelay, showPlace)
   */
  function renderRankings(container, rankings, context, cards, include, options = {}) {
    container.innerHTML = '';
    cards.forEach((config, index) => {
      const data = rankings[config.key];
      if (!include(config.key, data)) return;
      const card = document.createElement('div');
      card.className = 'ti-card overflow-hidden';
      const detailId = `ranking-panel-${config.key}-${index}`;

      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'flex w-full flex-col items-start gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-3 px-5 py-4 text-left bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary border-b border-base-200 cursor-pointer';
      button.setAttribute('aria-controls', detailId);
      button.setAttribute('aria-expanded', 'false');
      const heading = document.createElement('h2');
      heading.className = 'ti-card-title text-xl sm:text-2xl';
      heading.textContent = config.title;
      // The round the ranking covers: its year and the site's meet-level tag.
      const left = document.createElement('div');
      left.className = 'flex flex-wrap items-center gap-2';
      if (context?.year && context?.meet_type) {
        left.insertAdjacentHTML('beforeend',
          `<span class="text-sm font-semibold tabular-nums text-muted">${TI.esc(context.year)}</span>${TI.meetTag(context.meet_type)}`);
      }
      left.appendChild(heading);
      button.appendChild(left);
      const right = document.createElement('div');
      right.className = 'flex items-center justify-between gap-2 sm:gap-3 text-sm font-medium text-base-content/75 w-full sm:w-auto';
      const summary = document.createElement('span');
      summary.textContent = data ? `Rank ${data.rank} / ${data.total}` : 'No data yet';
      const chevron = buildChevronIcon();
      right.append(summary, chevron);
      button.appendChild(right);
      card.appendChild(button);

      const detail = document.createElement('div');
      detail.className = 'card-body space-y-4 hidden';
      detail.id = detailId;
      const description = document.createElement('p');
      description.className = 'text-sm text-muted';
      description.textContent = context?.year && context?.meet_type
        ? `${config.description} ${context.year} ${context.meet_type}s.` : config.description;
      detail.appendChild(description);
      if (!data) {
        const empty = document.createElement('p');
        empty.className = 'text-sm text-base-content/55 italic';
        empty.textContent = 'Not enough data to generate this ranking.';
        detail.appendChild(empty);
      } else {
        const headline = document.createElement('p');
        headline.className = 'text-lg sm:text-xl font-semibold text-base-content';
        headline.textContent = `Ranked ${data.rank} of ${data.total}`;
        detail.appendChild(headline);
        if (data.criteria) {
          const chips = document.createElement('div');
          chips.className = 'flex flex-wrap gap-2 text-xs sm:text-sm';
          criteriaEntries(config.key, data.criteria).forEach(([k, v]) => chips.appendChild(buildTag(`${formatLabel(k)}: ${v}`)));
          detail.appendChild(chips);
        }
        detail.appendChild(leaderboard(data.top_results || [], options));
      }
      button.addEventListener('click', () => {
        const expanded = !detail.classList.toggle('hidden');
        button.setAttribute('aria-expanded', expanded.toString());
        chevron.classList.toggle('rotate-180', expanded);
      });
      card.appendChild(detail);
      container.appendChild(card);
    });
  }

  window.ResultDetail = Object.freeze({ buildTag, wireProjectionsToggle, renderProjections, renderRankings });
})();
