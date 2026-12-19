/* Prediction reports (insights/2026-regional-predictions.html,
 * 2026-state-predictions.html, 2025-regional-predictions.html).
 *
 * Moved out of the templates' inline <script> blocks. The data comes in on
 * the elements themselves, never templated into JavaScript:
 *
 *   - Each projected-scores table longer than 10 rows has a "Show all"
 *     button (.show-all-btn) whose data-rows holds every row as JSON and
 *     whose data-tbody names the <tbody> it fills. Cells are filled with
 *     textContent, so a team name is never read as markup.
 *   - A [data-history-back] button goes back a page.
 */
document.addEventListener('DOMContentLoaded', () => {
  function renderRows(tbody, rows) {
    tbody.innerHTML = '';
    rows.forEach((row) => {
      const tr = document.createElement('tr');
      [['rp-place', row.place], ['', row.team], ['rp-score', row.score]].forEach(([cls, value]) => {
        const td = document.createElement('td');
        if (cls) td.className = cls;
        td.textContent = value == null ? '' : String(value);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  }

  document.querySelectorAll('.show-all-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tbody = document.getElementById(btn.dataset.tbody);
      let allRows = [];
      try { allRows = JSON.parse(btn.dataset.rows || '[]'); } catch (_) { allRows = []; }
      if (!tbody || !allRows.length) return;
      const expand = btn.getAttribute('aria-expanded') !== 'true';
      renderRows(tbody, expand ? allRows : allRows.slice(0, 10));
      TI.setMore(btn, expand ? 'Show fewer' : 'Show all', expand);
    });
  });

  document.querySelectorAll('[data-history-back]').forEach((btn) => {
    btn.addEventListener('click', () => history.back());
  });
});
