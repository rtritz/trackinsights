/* Qualifier pages: the pieces both pages draw.
 *
 * The Regional and State qualifier pages (regional-qualifiers.js,
 * state-qualifiers.js) list the same kind of event block in four places --
 * each event's qualifiers and the combined top list on each page. They were
 * four copies that drifted apart (one linked names, one did not). This is the
 * one: the table row, the event block's header (name, standard chip, back to
 * top) and its table.
 *
 * Exposed as window.QualifierRows. Loaded before the page script.
 */
(function () {
  'use strict';

  // The site's name links (.ti-name): dark at rest, crimson and underlined
  // on hover.
  const ATHLETE_LINK = 'ti-name';
  const SCHOOL_LINK = 'ti-name';

  /**
   * One <tr>: rank, name (linked to the athlete, or to the school for a relay),
   * grade, school (linked), result ("STAN" when it met the 3 Participant
   * Standard), place, and the meet the mark came from.
   *   rank -- the shown rank (TI.tieRanks gives tied marks the same one)
   *   host -- the meet column's text (sectional host, or regional host)
   */
  function row(entry, { rank, host }) {
    const esc = TI.esc;
    const tr = document.createElement('tr');
    const name = entry.name || entry.school || '-';
    const linkable = !entry.is_placeholder && name !== '-';
    let nameHtml = esc(name);
    if (linkable && entry.athlete_id) {
      nameHtml = `<a href="/athlete-dashboard/${encodeURIComponent(entry.athlete_id)}" class="${ATHLETE_LINK}">${esc(name)}</a>`;
    } else if (linkable && entry.school_id && !entry.name) {
      nameHtml = `<a href="/school-dashboard/${encodeURIComponent(entry.school_id)}" class="${SCHOOL_LINK}">${esc(name)}</a>`;
    }
    if (entry.qualifier_type === 'fill' || entry.is_callback) {
      nameHtml += ' <span class="text-blue-600 font-semibold">(callback)</span>';
    }
    if (entry.is_placeholder) tr.classList.add('text-orange-600', 'bg-orange-50');
    const school = entry.school || '';
    const schoolHtml = (!entry.is_placeholder && entry.school_id && school && school !== '-')
      ? `<a href="/school-dashboard/${encodeURIComponent(entry.school_id)}" class="${SCHOOL_LINK}">${esc(school)}</a>`
      : esc(school);
    const standard = Boolean(entry.met_standard) || entry.qualifier_type === 'standard';
    const resultHtml = esc(entry.result) + (standard ? ` <span class="ml-1">${TI.stanTag('Met the 3 Participant Standard')}</span>` : '');
    tr.innerHTML = `
      <td class="w-10 pr-1 font-semibold">${esc(rank)}</td>
      <td class="pl-1">${nameHtml}</td>
      <td>${esc(entry.grade)}</td>
      <td>${schoolHtml}</td>
      <td>${resultHtml}</td>
      <td>${esc(entry.place)}</td>
      <td>${esc(host)}</td>`;
    return tr;
  }

  const UP_ARROW = '<svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M10.707 3.293a1 1 0 00-1.414 0l-6 6a1 1 0 101.414 1.414L9 6.414V17a1 1 0 102 0V6.414l4.293 4.293a1 1 0 001.414-1.414l-6-6z" clip-rule="evenodd" /></svg>';

  /**
   * One event's <section>, with its header: the event name, the "State
   * standard" chip, and a back-to-top button. The jump-to-event strip
   * (event-jump.js) finds it by its id and data-chip-key.
   *   chipKey -- `${eventSlug(event)}-${index}`
   */
  function eventSection(eventBlock, chipKey) {
    const section = document.createElement('section');
    section.className = 'space-y-2';
    section.id = `event-${chipKey}`;
    section.dataset.chipKey = chipKey;

    const headerWrap = document.createElement('div');
    headerWrap.className = 'flex flex-wrap items-center gap-2 relative';
    const header = document.createElement('h3');
    header.className = 'ti-card-title text-lg';
    header.textContent = eventBlock.event;
    headerWrap.appendChild(header);
    if (eventBlock.standard_mark) {
      headerWrap.insertAdjacentHTML('beforeend', TI.standardChip(eventBlock.standard_mark));
    }

    const upArrowBtn = document.createElement('button');
    upArrowBtn.type = 'button';
    upArrowBtn.setAttribute('aria-label', 'Back to top');
    upArrowBtn.setAttribute('title', 'Back to top');
    upArrowBtn.className = 'up-arrow-btn absolute right-0 top-0 bg-white border border-base-300 rounded-full p-0.5 shadow-sm hover:border-primary hover:bg-primary/10 focus:bg-primary/20 focus:border-primary transition-colors outline-none cursor-pointer';
    upArrowBtn.innerHTML = UP_ARROW;
    upArrowBtn.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
    headerWrap.appendChild(upArrowBtn);

    section.appendChild(headerWrap);
    return section;
  }

  /** The "No qualifiers yet." line for an event with no rows. */
  function emptyLine(text) {
    const empty = document.createElement('p');
    empty.className = 'text-sm text-base-content/60';
    empty.textContent = text;
    return empty;
  }

  /**
   * An event's table (in a scrolling wrapper) with an empty <tbody>:
   * relays head the name column "School" and drop Grade. `hostLabel` heads
   * the last column ("Sectional Host" / "Regional Host"). Returns
   * { wrap, tbody }.
   */
  function eventTable(eventBlock, hostLabel, wrapClass = 'overflow-x-auto relative') {
    const isRelayEvent = String(eventBlock.event || '').startsWith('4 x ');
    const wrap = document.createElement('div');
    wrap.className = wrapClass;
    wrap.innerHTML = `
      <table class="table table-xs sm:table-sm w-full bg-white">
        <thead>
          <tr class="ti-thead">
            <th class="w-10"></th>
            <th class="text-left pl-1">${isRelayEvent ? 'School' : 'Name'}</th>
            <th>${isRelayEvent ? '' : 'Grade'}</th>
            <th>School</th>
            <th>Result</th>
            <th>Place</th>
            <th>${TI.esc(hostLabel)}</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>`;
    return { wrap, tbody: wrap.querySelector('tbody') };
  }

  /**
   * A combined top list's event body: the first 10 rows, with a "Show all N"
   * toggle under them when there are more. Ranks run across the full list
   * (TI.tieRanks), so they stay the same whether it is open or not.
   *   hostOf(row) -- the meet column's text for a row
   */
  function topListBody(eventBlock, rows, hostLabel, hostOf) {
    const ranks = TI.tieRanks(rows);
    const wrap = document.createElement('div');
    wrap.className = 'overflow-x-auto border border-base-200 rounded-lg';
    const tableHolder = document.createElement('div');
    wrap.appendChild(tableHolder);
    const draw = (expanded) => {
      const { wrap: tableWrap, tbody } = eventTable(eventBlock, hostLabel);
      (expanded ? rows : rows.slice(0, 10)).forEach((r, idx) => {
        tbody.appendChild(row(r, { rank: ranks[idx], host: hostOf(r) }));
      });
      tableHolder.innerHTML = '';
      tableHolder.appendChild(tableWrap);
    };
    let expanded = false;
    draw(expanded);
    if (rows.length > 10) {
      const footer = document.createElement('div');
      footer.className = 'flex justify-center border-t border-base-200 bg-base-100/40 px-2 py-2';
      const showAllBtn = TI.moreButton(`Show all ${rows.length}`);
      showAllBtn.addEventListener('click', () => {
        expanded = !expanded;
        draw(expanded);
        TI.setMore(showAllBtn, expanded ? 'Show fewer' : `Show all ${rows.length}`, expanded);
      });
      footer.appendChild(showAllBtn);
      wrap.appendChild(footer);
    }
    return wrap;
  }

  window.QualifierRows = Object.freeze({ row, eventSection, emptyLine, eventTable, topListBody });
})();
