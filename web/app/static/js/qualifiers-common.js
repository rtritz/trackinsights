/* Qualifier pages: the table row both pages draw.
 *
 * The Regional and State qualifier pages (regional-qualifiers.js,
 * state-qualifiers.js) list the same kind of row in four places -- each
 * event's qualifiers and the combined top list on each page. They were four
 * copies that drifted apart (one linked names, one did not). This is the one.
 *
 * Exposed as window.QualifierRows. Loaded before the page script.
 */
(function () {
  'use strict';

  // The site's name links: athletes red, schools dark; underline on hover.
  const ATHLETE_LINK = 'ti-name text-primary';
  const SCHOOL_LINK = 'ti-name hover:text-primary';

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
    const resultHtml = esc(entry.result) + (standard ? ' <span class="text-emerald-700 font-bold ml-1">STAN</span>' : '');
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

  window.QualifierRows = Object.freeze({ row });
})();
