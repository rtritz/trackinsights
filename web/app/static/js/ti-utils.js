/* Track Insights: small helpers every page script shares, as window.TI.
 *
 * Loaded in base.html's <head>, before any page script, so every script can
 * use TI.* without its own copy. (There is no bundler: this is a plain
 * script, and window.TI is how files share code.) Add a helper here when a
 * second page needs it -- not a third private copy.
 */
(function () {
  'use strict';

  const HTML_ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

  /** Text from the data, safe to put inside innerHTML. */
  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => HTML_ESCAPES[c]);
  }

  /** 1 -> "1st", 22 -> "22nd", 113 -> "113th"; no place (null, 0, NaN) -> "—". */
  function ordinal(value) {
    const n = Number(value);
    if (value == null || !Number.isFinite(n) || n < 1) return '—';
    const mod100 = n % 100;
    const suffix = (mod100 >= 11 && mod100 <= 13) ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th');
    return `${n}${suffix}`;
  }

  /** fn, called once input has paused for `wait` ms. */
  function debounce(fn, wait) {
    let timer = null;
    return function (...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, args), wait);
    };
  }

  /**
   * GET a JSON endpoint. Resolves to the parsed body; rejects with an Error
   * whose message is the API's {"error": ...} text (or a plain fallback), so
   * every page reports failures the same way. Pass an AbortSignal to cancel a
   * request that a newer one replaces.
   */
  async function fetchJSON(url, { signal } = {}) {
    const response = await fetch(url, { signal, headers: { Accept: 'application/json' } });
    let body = null;
    try { body = await response.json(); } catch (_) { body = null; }
    if (!response.ok) {
      throw new Error((body && body.error) || 'Something went wrong. Please try again.');
    }
    return body;
  }

  /**
   * Ranks for rows already sorted best first: equal marks share a rank and the
   * next mark skips ahead (1, 2, 2, 4), as every ranking on the site does.
   */
  function tieRanks(rows, key = 'result2') {
    const ranks = [];
    rows.forEach((row, i) => {
      const value = row ? row[key] : null;
      const tied = i > 0 && value != null && value === (rows[i - 1] || {})[key];
      ranks.push(tied ? ranks[i - 1] : i + 1);
    });
    return ranks;
  }

  /**
   * A mark as the site prints it -- the same rules as the server's
   * _format_result_display (web/app/queries/formatting.py), so a mark reads
   * the same on every page: times 10.85 / 1:52.34, distances 23-0.5 /
   * 5-11.25 (feet-inches with a dash, no trailing zeros). Rounds to the hundredth
   * before splitting off minutes or feet, so 119.996 is 2:00.00, never 1:60.00.
   * `field` is true for jumps and throws (value in inches).
   */
  function formatMark(value, field) {
    const n = Number(value);
    if (value == null || !Number.isFinite(n)) return '—';
    const hundredths = Math.round(n * 100);
    if (field) {
      const feet = Math.floor(hundredths / 1200);
      const inches = (hundredths - feet * 1200) / 100;
      return `${feet}-${String(Number(inches.toFixed(2)))}`;
    }
    if (hundredths >= 6000) {
      const minutes = Math.floor(hundredths / 6000);
      const rest = hundredths - minutes * 6000;
      return `${minutes}:${(rest / 100).toFixed(2).padStart(5, '0')}`;
    }
    return (hundredths / 100).toFixed(2);
  }

  // A "show more" toggle in the site's style (.ti-more: gray text and a
  // chevron that turns down while open). setMore(button, label, open) updates
  // it; the label goes in its own span so the chevron survives.
  const CHEVRON = '<svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M7.21 14.77a.75.75 0 0 1 .02-1.06L11.17 10 7.23 6.29a.75.75 0 1 1 1.04-1.08l4.5 4.25a.75.75 0 0 1 0 1.08l-4.5 4.25a.75.75 0 0 1-1.06-.02Z" clip-rule="evenodd"/></svg>';
  function setMore(button, label, open) {
    button.querySelector('[data-label]').textContent = label;
    button.setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  function moreButton(label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'ti-more text-sm';
    button.innerHTML = '<span data-label></span>' + CHEVRON;
    setMore(button, label, false);
    return button;
  }

  // A meet-level tag, the same as the meet_tag macro (components/_ui.html):
  // A small pill (a label, not a button): Sectional a gray outline, Regional
  // a red outline, State a rose fill (no outline); one width for all
  // three so the text beside them lines up.
  const MEET_TAG = {
    State: 'bg-blush-200 text-primary-deep',
    Regional: 'bg-white text-primary/70 inset-ring inset-ring-primary/30',
  };
  function meetTag(meetType) {
    const tone = MEET_TAG[meetType] || 'bg-white text-base-content/60 inset-ring inset-ring-base-300';
    return `<span class="inline-block min-w-16 whitespace-nowrap rounded-full px-2 py-px text-center text-[11px] font-medium leading-4 ${tone}">${esc(meetType)}</span>`;
  }
  // "STAN" beside a mark that meets the state standard, as the stan_tag macro.
  function stanTag(title) {
    return `<span class="inline-block rounded bg-stan-wash px-1.5 text-[11px] font-bold leading-5 tracking-wide text-stan"${title ? ` title="${esc(title)}"` : ''}>STAN</span>`;
  }
  // The event's "State standard x" chip, as the standard_chip macro.
  function standardChip(mark) {
    return `<span class="rounded-full border border-stan-line bg-stan-wash px-3 py-0.5 text-[13px] font-semibold text-stan">State standard ${esc(mark)}</span>`;
  }
  // A site color token's current value, for charts (canvas can't read CSS
  // classes): TI.color('primary') -> the crimson, TI.color('meet-state') ...
  function color(token) {
    return getComputedStyle(document.documentElement).getPropertyValue(`--color-${token}`).trim();
  }

  window.TI = Object.freeze({ esc, ordinal, debounce, fetchJSON, tieRanks, formatMark, moreButton, setMore,
    meetTag, stanTag, standardChip, color });
})();
