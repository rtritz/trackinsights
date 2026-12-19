// The meet page (templates/meet.html): the event picker -- one event at a
// time, the address keeps it (#100-meters), arrow keys move between events.
document.addEventListener('DOMContentLoaded', () => {
  // One event at a time; the address keeps it (#100-meters).
  const tracks = document.getElementById('event-tracks');
  const setOn = (b, on) => {
    (b.dataset.on || '').split(' ').filter(Boolean).forEach(c => b.classList.toggle(c, on));
    (b.dataset.off || '').split(' ').filter(Boolean).forEach(c => b.classList.toggle(c, !on));
  };
  const results = document.getElementById('results');
  const btns = [...document.querySelectorAll('.event-btn')];
  const panels = [...document.querySelectorAll('.event-panel')];
  const showEvent = (i, fromClick) => {
    btns.forEach(b => {
      const on = Number(b.dataset.event) === i;
      b.setAttribute('aria-selected', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
      setOn(b, on);
      // Keep the chosen pill in view inside the bar (sideways only, so the
      // page itself doesn't jump).
      const row = b.closest('.ti-seg');
      if (on && row && row.scrollWidth > row.clientWidth) {
        const left = b.offsetLeft - row.offsetLeft - row.clientWidth / 2 + b.offsetWidth / 2;
        row.scrollTo({ left: Math.max(0, left), behavior: fromClick ? 'smooth' : 'auto' });
      }
    });
    panels.forEach((p, j) => p.toggleAttribute('hidden', j !== i));
    const slug = btns.find(b => Number(b.dataset.event) === i)?.dataset.slug;
    if (fromClick && slug) history.replaceState(null, '', `#${slug}`);
    // Scrolled down into a long event? Bring the new event's top into view.
    if (fromClick && results) {
      const top = results.getBoundingClientRect().top;
      if (top < 0) window.scrollBy({ top: top - 8, behavior: 'smooth' });
    }
  };
  btns.forEach(b => b.addEventListener('click', () => showEvent(Number(b.dataset.event), true)));
  // Arrow keys move between the event tabs.
  const evBtns = btns;
  tracks?.addEventListener('keydown', ev => {
    if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
    const cur = evBtns.findIndex(b => b.getAttribute('aria-selected') === 'true');
    const next = evBtns[(cur + (ev.key === 'ArrowRight' ? 1 : evBtns.length - 1)) % evBtns.length];
    next.focus();
    showEvent(Number(next.dataset.event), true);
  });
  const fromHash = btns.find(b => b.dataset.slug === location.hash.slice(1));
  if (btns.length) showEvent(fromHash ? Number(fromHash.dataset.event) : 0, false);
});
