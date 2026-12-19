/* Regional Qualifiers.
 *
 * Moved out of insights/regional-qualifiers.html, where it sat as 706 lines inside a <script> tag.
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
  const completedField = pageConfig.completedField;
  const totalField = pageConfig.totalField;
  const missingField = pageConfig.missingField;
  const coverageUnit = pageConfig.coverageUnit;
  const loadErrorMessage = pageConfig.loadErrorMessage;
  const statusErrorMessage = pageConfig.statusErrorMessage;
  const detailUnavailableText = pageConfig.detailUnavailableText;
  const groupLabel = pageConfig.groupLabel;
  // The jump-to-event chip strip is shared with the other qualifiers
  // page; it lives in js/event-jump.js, loaded before this file.
  const { eventSlug, shortEventLabel, initEventJump, resetEventJump }
    = window.EventJump;

  // Only the current season (the newest year with results) is shown.
  const selectedYear = pageConfig.currentYear;

  const state = {
    year: selectedYear,
    gender: 'Boys',
    statusPayload: null,
    selectedRegional: null,
    detailRequestId: 0,
  };

  const genderGroup = document.getElementById('gender-group');
  const statusGrid = document.getElementById('status-grid');
  const detailSection = document.getElementById('detail-section');
  const detailTitle = document.getElementById('detail-title');
  const detailMessage = document.getElementById('detail-message');
  const detailLoading = document.getElementById('detail-loading');
  const detailContent = document.getElementById('detail-content');

  const genders = ['Boys', 'Girls'];

  function setLoading(isLoading) {
    detailLoading.classList.toggle('hidden', !isLoading);
  }

  // The site's two message styles: a failure is a daisyUI alert-error, and
  // anything else (pending, nothing yet) is a quiet .ti-note.
  function setMessage(text, tone = 'note') {
    detailMessage.className = tone === 'error' ? 'alert alert-error' : 'ti-note';
    // Callers pass text that is already safe (escaped data, or fixed wording).
    detailMessage.innerHTML = `<span>${text}</span>`;
  }

  function clearDetailTable() {
    detailSection.classList.add('hidden');
    detailContent.classList.add('hidden');
    detailContent.innerHTML = '';
    detailMessage.classList.add('hidden');
    detailTitle.textContent = '';
    resetEventJump();
  }

  function getRegionalHost(regionalNum) {
  const regionals = state.statusPayload?.regionals || [];
  const match = regionals.find((regional) => regional.regional_num === regionalNum);
    return match?.regional_host || 'Host TBD';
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
        state.selectedRegional = null;
        renderGenderButtons();
        clearDetailTable();
        fetchStatus();
      });
      genderGroup.appendChild(btn);
    });
  }

  // Each status request gets an id; an answer that arrives after a newer
  // request (a quick Boys/Girls switch) is dropped, as the detail requests do.
  let statusRequestId = 0;
  async function fetchStatus() {
    const requestId = ++statusRequestId;
    try {
      const payload = await TI.fetchJSON(`${apiStatusUrl}?gender=${encodeURIComponent(state.gender)}&year=${state.year}`);
      if (requestId !== statusRequestId) return;
      state.statusPayload = payload;
      renderRegionalCards();
    } catch (error) {
      if (requestId !== statusRequestId) return;
      statusGrid.innerHTML = '';
      setMessage(esc(statusErrorMessage), 'error');
    }
  }

  function renderRegionalCards() {
    statusGrid.innerHTML = '';
  const regionals = state.statusPayload?.regionals || [];

    regionals.forEach((regional) => {
      const ready = regional.status === 'ready';
      const card = document.createElement('article');
      card.className = 'rounded-lg border p-3 text-center transition-all';
      if (ready) {
        card.classList.add('border-primary', 'bg-white', 'cursor-pointer', 'hover:border-2', 'hover:shadow-lg', 'hover:border-primary');
      } else {
        card.classList.add('border-warning/40', 'bg-warning/5', 'cursor-pointer', 'hover:border-warning', 'hover:shadow-md', 'opacity-80');
      }

      if (ready) {
        card.innerHTML = `
          <h3 class="font-semibold text-sm">${groupLabel} #${regional.regional_num}</h3>
          <p class="text-xs text-base-content/60 mt-1">${esc(regional.regional_host || 'Host TBD')}</p>
        `;
        card.addEventListener('click', () => fetchRegionalDetail(regional.regional_num));
      } else {
        const missing = (regional.missing_sectionals || []);
        const missingText = missing.length
          ? `Awaiting Sectional${missing.length > 1 ? 's' : ''}: ${esc(missing.join(', '))}`
          : 'Waiting on Sectional results';
        card.innerHTML = `
          <h3 class="font-semibold text-sm">${groupLabel} #${regional.regional_num}</h3>
          <p class="text-xs font-semibold text-warning mt-1">Pending</p>
          <p class="text-xs text-base-content/50 mt-0.5">${missingText}</p>
        `;
        card.addEventListener('click', () => {
          detailSection.classList.remove('hidden');
          detailTitle.textContent = `${state.year} ${state.gender} ${groupLabel} #${regional.regional_num}`;
          detailContent.classList.add('hidden');
          detailContent.innerHTML = '';
          setMessage(`Pending — ${missingText}.`);
        });
      }

      statusGrid.appendChild(card);
    });
  }

  function renderDetail(payload) {
  const context = payload.context || {};
  const events = payload.events || [];
  const regionalNum = Number(context.regional_num);
  const safeRegionalNum = Number.isFinite(regionalNum) ? regionalNum : context.regional_num;
  const regionalHost = Number.isFinite(regionalNum) ? getRegionalHost(regionalNum) : 'Host TBD';
    detailSection.classList.remove('hidden');
    detailTitle.textContent = `${state.year} ${context.gender} ${groupLabel} #${safeRegionalNum} - ${regionalHost}`;

    if (context.status !== 'ready') {
      clearDetailTable();
      const missing = (context[missingField] || []).join(', ');
      const missingText = missing ? ` Missing ${coverageUnit}: ${esc(missing)}.` : '';
      detailSection.classList.remove('hidden');
      setMessage(`This ${groupLabel.toLowerCase()} is not ready yet. Coverage is ${context[completedField]}/${context[totalField]} ${coverageUnit} loaded.${missingText}`);
      return;
    }

    if (!events.length) {
      clearDetailTable();
      detailSection.classList.remove('hidden');
      setMessage('No qualifiers for this Regional yet.');
      return;
    }

    initEventJump(events);

    detailMessage.classList.add('hidden');
    detailContent.classList.remove('hidden');
    detailContent.innerHTML = '';

    events.forEach((eventBlock, index) => {
      // The event's header and table are shared with the other qualifier
      // lists (qualifiers-common.js).
      const section = QualifierRows.eventSection(eventBlock, `${eventSlug(eventBlock.event)}-${index}`);
      const qualifiers = Array.isArray(eventBlock.qualifiers) ? eventBlock.qualifiers : [];
      if (!qualifiers.length) {
        section.appendChild(QualifierRows.emptyLine('No qualifiers yet.'));
        detailContent.appendChild(section);
        return;
      }

      const { wrap, tbody } = QualifierRows.eventTable(eventBlock, 'Sectional Host',
        'overflow-x-auto border border-base-200 rounded-lg relative');
      // Tied marks share a rank (TI.tieRanks), across the full list.
      const qRanks = TI.tieRanks(qualifiers);
      qualifiers.forEach((row, index) => {
        tbody.appendChild(QualifierRows.row(row, { rank: qRanks[index], host: row.sectional_host }));
      });

      section.appendChild(wrap);
      detailContent.appendChild(section);
    });
  }

  async function fetchRegionalDetail(regionalNum) {
    state.selectedRegional = regionalNum;
    state.detailRequestId += 1;
  const requestId = state.detailRequestId;
    detailSection.classList.remove('hidden');
  const regionalHost = getRegionalHost(regionalNum);
    detailTitle.textContent = `${state.year} ${state.gender} ${groupLabel} #${regionalNum} - ${regionalHost}`;
    setLoading(true);
    detailContent.classList.add('hidden');
    detailContent.innerHTML = '';
    detailMessage.classList.add('hidden');

    try {
      const payload = await TI.fetchJSON(`${apiDetailUrl}?gender=${encodeURIComponent(state.gender)}&regional_num=${regionalNum}&year=${state.year}`);
      if (requestId !== state.detailRequestId) {
        return;
      }
      renderDetail(payload);
    } catch (error) {
      if (requestId !== state.detailRequestId) {
        return;
      }
      clearDetailTable();
      setMessage(esc(loadErrorMessage), 'error');
    } finally {
      if (requestId === state.detailRequestId) {
        setLoading(false);
      }
    }
  }

  renderGenderButtons();
  fetchStatus();

  // ---- Top List (combined across all regionals) ----
  const topListBtn = document.getElementById('top-list-btn');
  const topListState = { requestId: 0 };

  function renderTopList(payload) {
  const events = payload.events || [];
    detailSection.classList.remove('hidden');
    detailTitle.textContent = `${state.year} ${state.gender} Combined Regional Rankings`;
    detailMessage.classList.add('hidden');

    if (!events.length) {
      clearDetailTable();
      detailSection.classList.remove('hidden');
      detailTitle.textContent = `${state.year} ${state.gender} Combined Regional Rankings`;
      setMessage('No Regional results yet.');
      return;
    }

    initEventJump(events);
    detailContent.classList.remove('hidden');
    detailContent.innerHTML = '';

    events.forEach((eventBlock, index) => {
      const section = QualifierRows.eventSection(eventBlock, `${eventSlug(eventBlock.event)}-${index}`);
      const rows = Array.isArray(eventBlock.qualifiers) ? eventBlock.qualifiers : [];
      section.appendChild(rows.length
        ? QualifierRows.topListBody(eventBlock, rows, 'Sectional Host', (row) => row.sectional_host)
        : QualifierRows.emptyLine('No entries yet.'));
      detailContent.appendChild(section);
    });
  }

  async function fetchTopList() {
    topListState.requestId += 1;
  const requestId = topListState.requestId;
    state.selectedRegional = null;
    detailSection.classList.remove('hidden');
    detailTitle.textContent = `${state.year} ${state.gender} Combined Regional Rankings`;
    detailContent.classList.add('hidden');
    detailContent.innerHTML = '';
    detailMessage.classList.add('hidden');
    setLoading(true);
    try {
      const payload = await TI.fetchJSON(`/api/regional-qualifiers/top-list?gender=${encodeURIComponent(state.gender)}&year=${state.year}`);
      if (requestId !== topListState.requestId) return;
      renderTopList(payload);
    } catch (error) {
      if (requestId !== topListState.requestId) return;
      clearDetailTable();
      detailSection.classList.remove('hidden');
      detailTitle.textContent = `${state.year} ${state.gender} Combined Regional Rankings`;
      setMessage('The rankings didn\'t load. Try again.', 'error');
    } finally {
      if (requestId === topListState.requestId) {
        setLoading(false);
      }
    }
  }

  if (topListBtn) {
    topListBtn.addEventListener('click', () => {
      fetchTopList();
      detailSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }
});
