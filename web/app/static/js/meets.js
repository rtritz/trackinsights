// The tournament page (templates/meets.html): Sectional folds on phones, and
// "Find your school" -> that school's playoff path (in place of the bracket).
document.addEventListener('DOMContentLoaded', () => {

  // A meet name cut off to fit its row gets its full name as a tooltip;
  // one that fits gets none (a tooltip repeating visible text is noise).
  const fit = () => document.querySelectorAll('[data-fit]').forEach(el => {
    if (el.scrollWidth > el.clientWidth) el.title = el.textContent.trim();
    else el.removeAttribute('title');
  });
  fit();
  let fitTimer;
  window.addEventListener('resize', () => { clearTimeout(fitTimer); fitTimer = setTimeout(fit, 150); });

  // Phones: "Show N Sectionals" opens a Regional's list (site.css hides it
  // on small screens unless the card is .is-open; wider screens always show it).
  const setRegionalOpen = (card, open) => {
    card.classList.toggle('is-open', open);
    const btn = card.querySelector('.sect-toggle');
    if (!btn) return;
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    const label = btn.querySelector('.sect-toggle-label');
    if (!btn.dataset.showLabel) btn.dataset.showLabel = label.textContent;
    label.textContent = open ? 'Hide Sectionals' : btn.dataset.showLabel;
  };
  document.querySelectorAll('.sect-toggle').forEach(btn => btn.addEventListener('click', () => {
    const card = btn.closest('[data-regional]');
    setRegionalOpen(card, !card.classList.contains('is-open'));
    fit();
  }));

  // Find your school -> its playoff path.
  const dataEl = document.getElementById('meet-data');
  const input = document.getElementById('school-find');
  if (!dataEl || !input) return;
  const data = JSON.parse(dataEl.textContent);
  const list = document.getElementById('school-list');
  const clearBtn = document.getElementById('school-find-clear');
  const view = document.getElementById('school-view');
  const bracket = document.getElementById('bracket');
  const regionalsById = new Map(data.regionals.map(r => [r.id, r]));
  // Each school entered at a Sectional -> that Sectional and its Regional.
  const bySchool = new Map();
  data.sectionals.filter(Boolean).forEach(x => Object.keys(x.meet.standings).forEach(name => {
    if (!bySchool.has(name)) bySchool.set(name, { name, paths: [] });
    bySchool.get(name).paths.push({ sectional: x.meet, regional: regionalsById.get(x.regional) || null });
  }));
  const names = [...bySchool.keys()].sort((x, y) => x.localeCompare(y));

  // --- The playoff path.
  const arrow = '<svg class="h-5 w-5 shrink-0 rotate-90 text-base-content/30 sm:rotate-0" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M3 10a.75.75 0 0 1 .75-.75h10.64l-4.19-3.96a.75.75 0 1 1 1.04-1.08l5.5 5.25a.75.75 0 0 1 0 1.08l-5.5 5.25a.75.75 0 1 1-1.04-1.08l4.19-3.96H3.75A.75.75 0 0 1 3 10Z" clip-rule="evenodd"/></svg>';
  const pts = p => `${p % 1 ? p : p.toFixed(0)} pt${p === 1 ? '' : 's'}`;
  const step = (kind, meet, school) => {
    const reached = !!meet && school in meet.standings;   // every entrant has a standing
    const st = reached ? meet.standings[school] : null;
    let result;
    if (!meet) result = '<span class="text-base-content/45">—</span>';
    else if (!reached) result = '<span class="text-base-content/45">Didn\'t advance</span>';
    else if (st && st[0] === 1 && st[1] > 0) result = `<span class="font-semibold text-primary">Champion</span><span class="text-base-content/55"> · ${pts(st[1])}</span>`;
    else if (st) result = `<span class="font-semibold text-base-content">${TI.ordinal(st[0])}</span><span class="text-base-content/55"> · ${pts(st[1])}</span>`;
    else result = '<span class="text-base-content/55">Competed</span>';
    const body = `<span class="block text-[11px] font-semibold uppercase tracking-wider ${reached ? 'text-base-content/50' : 'text-base-content/35'}">${kind}</span>` +
      `<span class="mt-0.5 block font-semibold leading-snug ${reached ? 'text-base-content' : 'text-base-content/45'}">${meet ? TI.esc(meet.label) : 'Not placed'}</span>` +
      `<span class="mt-1 block text-sm">${result}</span>`;
    return reached
      ? `<a href="${TI.esc(meet.url)}" class="block w-full min-w-0 flex-1 rounded-xl border border-base-200 bg-white px-4 py-3 shadow-sm transition hover:-translate-y-0.5 hover:border-base-300 hover:shadow-md">${body}</a>`
      : `<div class="block w-full min-w-0 flex-1 rounded-xl border border-dashed border-base-300 bg-base-200/30 px-4 py-3">${body}</div>`;
  };
  const showPath = hit => {
    const logo = data.logos[hit.name];
    const paths = hit.paths.map(p => {
      const steps = [step('Sectional', p.sectional, hit.name), step('Regional', p.regional, hit.name), step('State', data.state, hit.name)];
      return `<div class="mt-4 flex flex-col items-center gap-2 sm:flex-row sm:items-stretch">${steps.join(`<span class="grid place-items-center">${arrow}</span>`)}</div>`;
    }).join('');
    view.innerHTML =
      `<div class="flex flex-wrap items-center justify-between gap-3">` +
        `<div class="flex min-w-0 items-center gap-3">` +
          (logo ? `<img src="${TI.esc(logo)}" alt="" class="h-11 w-11 shrink-0 object-contain">` : '') +
          `<div class="min-w-0"><p class="truncate font-impact text-2xl italic leading-tight tracking-wide text-primary">${TI.esc(hit.name)}</p>` +
          `<p class="text-sm text-base-content/60">${view.dataset.season} ${view.dataset.gender} playoff path</p></div>` +
        `</div>` +
        `<button type="button" id="school-view-close" class="inline-flex items-center gap-1.5 rounded-lg border border-base-300 px-3 py-1.5 text-sm font-medium text-base-content/70 transition hover:border-base-content/40 hover:text-base-content">${'<svg class="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z"/></svg>'}Show all schools</button>` +
      `</div>` + paths;
    view.hidden = false;
    bracket.hidden = true;
    document.getElementById('school-view-close').addEventListener('click', showAll);
  };
  const showAll = () => {
    view.hidden = true;
    view.innerHTML = '';
    bracket.hidden = false;
    input.value = '';
    clearBtn.hidden = true;
    input.focus();
  };

  // --- The suggestion list.
  let options = [], active = -1;
  const setList = open => { list.hidden = !open; input.setAttribute('aria-expanded', open ? 'true' : 'false'); };
  const render = () => {
    const q = input.value.trim().toLowerCase();
    clearBtn.hidden = !input.value;
    if (!q) { options = []; active = -1; list.innerHTML = ''; setList(false); return; }
    const starts = [], contains = [];
    names.forEach(n => { const l = n.toLowerCase(); if (l.startsWith(q)) starts.push(n); else if (l.includes(q)) contains.push(n); });
    options = starts.concat(contains).slice(0, 8);
    active = options.length ? 0 : -1;
    if (!options.length) {
      list.innerHTML = '<li class="px-3 py-2 text-base-content/55" role="presentation">No school by that name in these meets</li>';
      setList(true);
      return;
    }
    list.innerHTML = options.map((n, i) => {
      const at = n.toLowerCase().indexOf(q);
      const label = TI.esc(n.slice(0, at)) + '<span class="font-semibold text-base-content">' + TI.esc(n.slice(at, at + q.length)) + '</span>' + TI.esc(n.slice(at + q.length));
      const logo = data.logos[n];
      return `<li id="school-opt-${i}" role="option" data-i="${i}" aria-selected="${i === active}" class="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-base-content/75 ${i === active ? 'bg-base-200/70' : ''}">` +
        (logo ? `<img src="${TI.esc(logo)}" alt="" class="h-5 w-5 shrink-0 object-contain">` : '<span class="h-5 w-5 shrink-0"></span>') + `<span class="truncate">${label}</span></li>`;
    }).join('');
    input.setAttribute('aria-activedescendant', 'school-opt-0');
    setList(true);
  };
  const highlight = i => {
    active = i;
    [...list.querySelectorAll('[role="option"]')].forEach((li, j) => {
      li.classList.toggle('bg-base-200/70', j === i);
      li.setAttribute('aria-selected', j === i ? 'true' : 'false');
      if (j === i) li.scrollIntoView({ block: 'nearest' });
    });
    input.setAttribute('aria-activedescendant', `school-opt-${i}`);
  };
  const choose = name => {
    const hit = bySchool.get(name);
    if (!hit) return;
    input.value = hit.name;
    clearBtn.hidden = false;
    setList(false);
    showPath(hit);
  };

  input.addEventListener('input', render);
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' && options.length) { e.preventDefault(); highlight((active + 1) % options.length); }
    else if (e.key === 'ArrowUp' && options.length) { e.preventDefault(); highlight((active - 1 + options.length) % options.length); }
    else if (e.key === 'Enter') { e.preventDefault(); if (active >= 0) choose(options[active]); }
    else if (e.key === 'Escape') { setList(false); }
  });
  list.addEventListener('mousedown', e => {
    const li = e.target.closest('[role="option"]');
    if (!li) return;
    e.preventDefault();
    choose(options[Number(li.dataset.i)]);
  });
  list.addEventListener('mousemove', e => {
    const li = e.target.closest('[role="option"]');
    if (li && Number(li.dataset.i) !== active) highlight(Number(li.dataset.i));
  });
  input.addEventListener('blur', () => setTimeout(() => setList(false), 120));
  clearBtn.addEventListener('click', showAll);
});
