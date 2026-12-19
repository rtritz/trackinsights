/* State Qualifiers.
 *
 * Moved out of insights/state-qualifiers.html, where it sat as 763 lines inside a <script> tag.
 *
 * This page is configured by its route -- the API it calls and the wording it
 * shows differ between the regional and state versions. Those settings used to
 * be templated straight into `const` declarations, which is what kept the code
 * stuck in the template. They now arrive as JSON in a
 * <script type="application/json" id="page-config"> block, read below.
 *
 * If you add a setting: add it to the JSON block in the template and read it
 * here. Do not template values into JavaScript.
 */

document.addEventListener('DOMContentLoaded', () => {
  // Names, schools and hosts come from the data and go into innerHTML below,
  // so every one is escaped: a name with & or < must show as typed, never
  // become markup.
  const esc = TI.esc;
  const pageConfig = JSON.parse(
      document.getElementById('page-config').textContent);
  const apiStatusUrl = pageConfig.apiStatusUrl;
  const apiDetailUrl = pageConfig.apiDetailUrl;
  const loadErrorMessage = pageConfig.loadErrorMessage;
  const statusErrorMessage = pageConfig.statusErrorMessage;
  const pendingText = pageConfig.pendingText;
  // The jump-to-event chip strip is shared with the other qualifiers
  // page; it lives in js/event-jump.js, loaded before this file.
  const { eventSlug, shortEventLabel, initEventJump, resetEventJump }
    = window.EventJump;

  const params = new URLSearchParams(window.location.search);
  // Only the current season (the newest year with results) is shown.
  const selectedYear = pageConfig.currentYear;

  const initialView = (params.get('view') === 'combined') ? 'combined' : 'qualifiers';

  const state = {
    year: selectedYear,
    gender: 'Boys',
    view: initialView,
    statusPayload: null,
    autoSwitchTried: false,
    regionalHosts: {},
    regionalsLoaded: 0,
    combinedCache: {},
  };

  const genderGroup = document.getElementById('gender-group');
  const statusLine = document.getElementById('status-line');
  // Removed loading indicators
  const resultsOuter = document.getElementById('results-outer');
  const detailLoading = document.getElementById('detail-loading');
  const detailContent = document.getElementById('detail-content');
  const topListBtn = document.getElementById('top-list-btn');
  const genders = ['Boys', 'Girls'];

  function setBanner(text, tone = 'info') {
    if (!text) {
      statusLine.classList.add('hidden');
      statusLine.textContent = '';
      return;
    }

    // The site's two message styles: a failure is a daisyUI alert-error, and
    // anything else (pending, nothing yet) is a quiet .ti-note.
    statusLine.className = tone === 'error' ? 'alert alert-error' : 'ti-note';
    // The line sits in the results card, which clearResults() hides.
    if (resultsOuter) resultsOuter.classList.remove('hidden');
    statusLine.textContent = text;
  }

  function renderGenderButtons() {
    genderGroup.innerHTML = '';
    genders.forEach((gender) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      // Same switch as the school page's Boys/Girls control.
      const on = gender === state.gender;
      btn.className = 'rounded-md px-3.5 py-1 text-sm transition focus-visible:outline-2 focus-visible:outline-primary '
        + (on ? 'bg-white font-semibold text-primary shadow-sm' : 'font-medium text-base-content/60 hover:text-base-content');
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = gender;
      btn.addEventListener('click', () => {
        if (state.gender === gender) return;
        state.gender = gender;
        state.autoSwitchTried = true;
        renderGenderButtons();
        fetchStatus();
      });
      genderGroup.appendChild(btn);
    });
  }

  function clearResults() {
    if (resultsOuter) resultsOuter.classList.add('hidden');
    detailContent.classList.add('hidden');
    detailContent.innerHTML = '';
    resetEventJump();
  }

  function renderPending() {
    clearResults();
    setBanner('Pending', 'warning');
  }

  function renderDetail(payload) {
  const context = payload.context || {};
  const events = Array.isArray(payload.events) ? payload.events : [];

    if (context.status !== 'ready') {
      renderPending();
      return;
    }

    if (!events.length) {
      clearResults();
      setBanner('No qualifiers for State yet.', 'warning');
      return;
    }

    initEventJump(events);

    setBanner('', 'info');
    if (resultsOuter) resultsOuter.classList.remove('hidden');
    detailContent.classList.remove('hidden');
    detailContent.innerHTML = '';

    events.forEach((eventBlock, index) => {
      // Insert header above the 100 Meters event only, for the qualifiers view
      if (
        index === 0 &&
        eventBlock.event === '100 Meters' &&
        (state.gender === 'Boys' || state.gender === 'Girls') &&
        state.view === 'qualifiers'
      ) {
        const qualifiersHeader = document.createElement('h2');
        qualifiersHeader.className = 'ti-card-title text-xl sm:text-2xl mb-2 text-left';
        qualifiersHeader.textContent = `${state.year} ${state.gender} Unofficial State Qualifiers`;
        detailContent.appendChild(qualifiersHeader);
      }

      // The event's header and table are shared with the other qualifier
      // lists (qualifiers-common.js).
      const section = QualifierRows.eventSection(eventBlock, `${eventSlug(eventBlock.event)}-${index}`);
      const qualifiers = Array.isArray(eventBlock.qualifiers) ? eventBlock.qualifiers : [];
      if (!qualifiers.length) {
        section.appendChild(QualifierRows.emptyLine('No qualifiers yet.'));
        detailContent.appendChild(section);
        return;
      }

      const { wrap, tbody } = QualifierRows.eventTable(eventBlock, 'Regional Host',
        'overflow-x-auto border border-base-200 rounded-lg');
      // Tied marks share a rank, as on the Regional page.
      const ranks = TI.tieRanks(qualifiers);
      qualifiers.forEach((row, index) => {
        tbody.appendChild(QualifierRows.row(row, { rank: ranks[index], host: row.sectional_host }));
      });

      section.appendChild(wrap);
      detailContent.appendChild(section);
    });
  }

  let statusRequestId = 0;
  async function fetchStatus() {
    clearResults();
    statusLine.classList.add('hidden');
    statusLine.textContent = '';

    // An answer that arrives after a newer request (a quick Boys/Girls
    // switch) is dropped, as the combined-list requests do.
    const requestId = ++statusRequestId;
    let spinnerTimeout = setTimeout(() => {
      detailLoading.classList.remove('hidden');
    }, 500);

    try {
      // Each step reports its own failure in the page's wording.
      const payload = await TI.fetchJSON(`${apiStatusUrl}?gender=${encodeURIComponent(state.gender)}&year=${state.year}`)
        .catch(() => { throw new Error(statusErrorMessage); });
      if (requestId !== statusRequestId) { clearTimeout(spinnerTimeout); return; }
      state.statusPayload = payload;
      state.regionalHosts = payload.regional_hosts || {};
      state.regionalsLoaded = Number(payload.completed_regionals || (payload.loaded_regionals || []).length || 0);
      renderViewTabs();

      // If the user has selected 'combined' but no regionals are loaded for this
      // gender/year, fall back to the qualifiers view so they always see content.
      if (state.view === 'combined' && state.regionalsLoaded <= 0) {
        setView('qualifiers', { fetch: false });
      }

      if (state.view === 'combined') {
        clearTimeout(spinnerTimeout);
        detailLoading.classList.add('hidden');
        await fetchTopList();
        return;
      }

      if (payload.status !== 'ready') {
        if (!state.autoSwitchTried) {
          state.autoSwitchTried = true;
          const otherGender = state.gender === 'Boys' ? 'Girls' : 'Boys';
          try {
            const otherPayload = await TI.fetchJSON(`${apiStatusUrl}?gender=${encodeURIComponent(otherGender)}&year=${state.year}`);
            if (otherPayload.status === 'ready') {
              state.gender = otherGender;
              renderGenderButtons();
              clearTimeout(spinnerTimeout);
              detailLoading.classList.add('hidden');
              await fetchStatus();
              return;
            }
          } catch (_) { /* ignore probe failure, fall through to Pending */ }
        }
        clearTimeout(spinnerTimeout);
        detailLoading.classList.add('hidden');
        renderPending(payload);
        return;
      }

      const detailPayload = await TI.fetchJSON(`${apiDetailUrl}?gender=${encodeURIComponent(state.gender)}&year=${state.year}`)
        .catch(() => { throw new Error(loadErrorMessage); });
      if (requestId !== statusRequestId) { clearTimeout(spinnerTimeout); return; }
      clearTimeout(spinnerTimeout);
      detailLoading.classList.add('hidden');
      renderDetail(detailPayload);
    } catch (error) {
      clearTimeout(spinnerTimeout);
      if (requestId !== statusRequestId) return;
      detailLoading.classList.add('hidden');
      clearResults();
      renderViewTabs();
      setBanner(error.message || loadErrorMessage, 'error');
    }
  }

  renderGenderButtons();
  renderViewTabs();
  fetchStatus();

  // ---- Combined Regional Rankings (top list across all 8 regionals) ----
  const topListState = { requestId: 0 };

  // A row's meet column on the combined list: its regional's host.
  function regionalHostOf(row) {
    return (row.regional_num != null && state.regionalHosts)
      ? (state.regionalHosts[row.regional_num] || state.regionalHosts[String(row.regional_num)] || '')
      : '';
  }

  function renderTopList(payload) {
  const events = payload.events || [];

    setBanner('', 'info');

    if (!events.length) {
      detailContent.classList.add('hidden');
      detailContent.innerHTML = '';
      resetEventJump();
      setBanner('No Regional results yet.', 'warning');
      return;
    }

    if (resultsOuter) resultsOuter.classList.remove('hidden');
    detailContent.classList.add('hidden');
    detailContent.innerHTML = '';
    initEventJump(events);
    detailContent.classList.remove('hidden');

    events.forEach((eventBlock, index) => {

      // Insert header above the 100 Meters event only, for the combined view
      if (
        index === 0 &&
        eventBlock.event === '100 Meters' &&
        (state.gender === 'Boys' || state.gender === 'Girls') &&
        state.view === 'combined'
      ) {
        const combinedHeader = document.createElement('h2');
        combinedHeader.className = 'ti-card-title text-xl sm:text-2xl mb-2 text-left';
        combinedHeader.textContent = `${state.year} ${state.gender} Combined Regional Results`;
        detailContent.appendChild(combinedHeader);
      }

      const section = QualifierRows.eventSection(eventBlock, `${eventSlug(eventBlock.event)}-${index}`);
      const rows = Array.isArray(eventBlock.qualifiers) ? eventBlock.qualifiers : [];
      section.appendChild(rows.length
        ? QualifierRows.topListBody(eventBlock, rows, 'Regional Host', regionalHostOf)
        : QualifierRows.emptyLine('No entries yet.'));
      detailContent.appendChild(section);
    });
  }

  async function fetchTopList() {
    topListState.requestId += 1;
  const requestId = topListState.requestId;
    clearResults();
    statusLine.classList.add('hidden');
    statusLine.textContent = '';

  const cacheKey = `${state.gender}|${state.year}`;
  const cached = state.combinedCache[cacheKey];
    if (cached) {
      renderTopList(cached);
      detailLoading.classList.add('hidden');
      return;
    }
    let spinnerTimeout = setTimeout(() => {
      detailLoading.classList.remove('hidden');
    }, 500);
    try {
      const payload = await TI.fetchJSON(`/api/regional-qualifiers/top-list?gender=${encodeURIComponent(state.gender)}&year=${state.year}&source=results`)
        .catch(() => { throw new Error('The combined Regional results didn\'t load. Try again.'); });
      if (requestId !== topListState.requestId) {
        clearTimeout(spinnerTimeout);
        detailLoading.classList.add('hidden');
        return;
      }
      state.combinedCache[cacheKey] = payload;
      clearTimeout(spinnerTimeout);
      detailLoading.classList.add('hidden');
      renderTopList(payload);
    } catch (error) {
      if (requestId !== topListState.requestId) {
        clearTimeout(spinnerTimeout);
        detailLoading.classList.add('hidden');
        return;
      }
      detailContent.classList.add('hidden');
      detailContent.innerHTML = '';
      resetEventJump();
      clearTimeout(spinnerTimeout);
      detailLoading.classList.add('hidden');
      setBanner(error.message || 'The combined Regional results didn\'t load. Try again.', 'error');
    }
  }

  function renderViewTabs() {
  const combinedAvailable = state.regionalsLoaded > 0;

    if (topListBtn) {
      topListBtn.classList.toggle('hidden', !combinedAvailable);
      topListBtn.disabled = !combinedAvailable;
      const isActive = state.view === 'combined';
      topListBtn.classList.toggle('btn-outline', !isActive);
      topListBtn.classList.toggle('btn-primary', isActive);
      topListBtn.classList.toggle('text-primary', !isActive);
      topListBtn.classList.toggle('text-primary-content', isActive);
      topListBtn.setAttribute('aria-pressed', isActive ? 'true' : 'false');

      const labelText = isActive
        ? 'Back to Unofficial State Qualifiers'
        : 'Combined Regional Results';
      topListBtn.title = labelText;
      topListBtn.setAttribute('aria-label', labelText);
      const labelEl = document.getElementById('top-list-btn-label');
      if (labelEl) labelEl.textContent = labelText;
      const iconEl = document.getElementById('top-list-btn-icon');
      if (iconEl) {
        iconEl.innerHTML = isActive
          ? '<svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M9.707 14.707a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 1.414L7.414 9H15a1 1 0 110 2H7.414l2.293 2.293a1 1 0 010 1.414z" clip-rule="evenodd" /></svg>'
          : '<svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 6h13" /><path d="M8 12h13" /><path d="M8 18h13" /><path d="M4 5l1 1L4 7" /><path d="M4 11l1 1-1 1" /><path d="M4 17l1 1-1 1" /></svg>';
      }
    }
  }

  function setView(view, { fetch = true } = {}) {
    if (view !== 'qualifiers' && view !== 'combined') return;
    if (state.view === view) return;
    state.view = view;
  const nextUrl = new URL(window.location.href);
    if (view === 'combined') {
      nextUrl.searchParams.set('view', 'combined');
    } else {
      nextUrl.searchParams.delete('view');
    }
    window.history.replaceState({}, '', nextUrl.toString());
    renderViewTabs();
    if (fetch) {
      fetchStatus();
    }
  }

  if (topListBtn) {
    topListBtn.addEventListener('click', () => {
      if (topListBtn.disabled) return;
      setView(state.view === 'combined' ? 'qualifiers' : 'combined');
    });
  }
});
