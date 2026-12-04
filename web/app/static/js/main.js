document.addEventListener('DOMContentLoaded', function () {
  // Keep arrows on page text scrolling the page, even if browser caret
  // browsing is enabled. Inputs, links, and widgets keep their own keys.
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey
        || !['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    if (event.target instanceof Element && event.target.closest(
      'input, textarea, select, button, a, [contenteditable]:not([contenteditable="false"]), [role="tab"], [role="slider"], [role="listbox"]'
    )) return;
    event.preventDefault();
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      window.scrollBy({top: event.key === 'ArrowDown' ? 48 : -48, behavior: 'instant'});
    }
  });

  const normalizeEventSearch = value => value.toLowerCase().replace(/×/g, 'x').replace(/\s+/g, '');
  const searchWords = value => String(value || '').toLowerCase().replace(/×/g, 'x').match(/[a-z0-9]+/g) || [];
  const eventCatalog = Array.from(document.querySelectorAll('.events-dropdown [data-event-name]'))
    .map(link => ({
      type: 'event',
      event: link.dataset.eventName,
      name: link.textContent.trim(),
      url: link.getAttribute('href'),
      searchName: normalizeEventSearch(`${link.textContent.trim()} ${link.dataset.eventName}`),
    }));

  const setupSearch = (form, searchInput, resultsDiv) => {
    if (!form || !searchInput || !resultsDiv) {
      return;
    }

    let abortController = null;
    let searchTimeout = null;
    let currentResults = []; // Track current search results

    const navigateToResult = (item) => {
      if (item.type === 'school') {
        window.location.href = `/school-dashboard/${item.id}`;
      } else if (item.type === 'athlete') {
        window.location.href = `/athlete-dashboard/${item.id}`;
      } else if (item.type === 'event') {
        window.location.href = item.url;
      } else if (item.type === 'page') {
        window.location.href = item.url;
      }
    };

    const performSearch = async (query) => {
      if (abortController) {
        abortController.abort();
      }

      if (searchTimeout) {
        clearTimeout(searchTimeout);
        searchTimeout = null;
      }

      if (!query) {
        resultsDiv.innerHTML = '';
        resultsDiv.classList.remove('open');
        currentResults = [];
        return;
      }

      resultsDiv.innerHTML = '<div class="loading">Searching...</div>';
      resultsDiv.classList.add('open');

      abortController = new AbortController();

      try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`, {
          signal: abortController.signal,
        });
        if (!res.ok) throw new Error('Search request failed');
        const data = await res.json();
        const normalizedQuery = normalizeEventSearch(query);
        const knownUrls = new Set(data.filter(item => item.type === 'event').map(item => item.url));
        const matchingEvents = eventCatalog
          .filter(item => item.searchName.includes(normalizedQuery) && !knownUrls.has(item.url));
        data.push(...matchingEvents);
        const queryWords = searchWords(query);
        const exactWordMatch = (item) => {
          const resultWords = new Set(searchWords(`${item.name || ''} ${item.school || ''} ${item.event || ''}`));
          return queryWords.length > 0 && queryWords.every(word => resultWords.has(word));
        };
        data.sort((left, right) => {
          const exactDifference = Number(exactWordMatch(right)) - Number(exactWordMatch(left));
          if (exactDifference) return exactDifference;
          return String(left.name || '').localeCompare(String(right.name || ''), undefined, {
            sensitivity: 'base',
            numeric: true,
          });
        });
        currentResults = data; // Store results for Enter key handling
        if (data.length === 0) {
          resultsDiv.innerHTML = '<div class="no-results">No results found for "' + escapeHtml(query) + '"</div>';
          resultsDiv.classList.add('open');
        } else {
          resultsDiv.innerHTML = '';
          const ul = document.createElement('ul');
          ul.className = 'list-none p-0 m-0';

          data.forEach(item => {
            const li = document.createElement('li');
            li.className = 'mb-2';
            const btn = document.createElement('button');
            btn.className = 'btn btn-ghost p-2 px-4 bg-gray-100 rounded-full w-full text-left justify-between flex';

            if (item.type === 'school') {
              btn.innerHTML = `
                            <span class="result-text">${escapeHtml(item.name)}</span>
                            <span class="result-badge font-bold border-2 border-green-500 text-green-600 rounded-full px-3 py-0.5 text-sm whitespace-nowrap" style="margin-right:4px;">School</span>
                        `.trim();
              btn.addEventListener('click', () => {
                window.location.href = `/school-dashboard/${item.id}`;
                console.log('Navigating to school ID:', item.id);
              });
            } else if (item.type === 'athlete') {
              let gender = (item.gender || '').toLowerCase();
              let genderBadgeClass = '';
              let genderLabel = '';

              if (gender === 'b' || gender === 'boys') {
                genderBadgeClass = 'border-blue-500 text-blue-600';
                genderLabel = 'Boys';
              } else if (gender === 'g' || gender === 'girls') {
                genderBadgeClass = 'border-pink-500 text-pink-600';
                genderLabel = 'Girls';
              } else {
                genderBadgeClass = 'border-gray-400 text-gray-600';
                genderLabel = escapeHtml(item.gender || 'A');
              }

              const classYear = item.graduation_year ? escapeHtml(item.graduation_year) : '00';
        btn.innerHTML = `
              <span class="result-text">${escapeHtml(item.name)}, Class of ${classYear} - ${escapeHtml(item.school || '')}</span>
              <span class="result-badge font-bold border-2 rounded-full px-1 ${genderBadgeClass}" style="margin-right:4px;">${genderLabel}</span>
            `.trim();
              btn.addEventListener('click', () => {
                window.location.href = `/athlete-dashboard/${item.id}`;
                console.log('Navigating to athlete ID:', item.id);
              });
            } else if (item.type === 'event') {
              btn.innerHTML = `
                <span class="result-text">${escapeHtml(item.name)}</span>
                <span class="result-badge font-bold border-2 border-primary text-primary rounded-full px-3 py-0.5 text-sm whitespace-nowrap" style="margin-right:4px;">Event</span>
              `.trim();
              btn.addEventListener('click', () => navigateToResult(item));
            } else if (item.type === 'page') {
              btn.innerHTML = `
                <span class="result-text">${escapeHtml(item.name)}</span>
                <span class="result-badge font-bold border-2 border-primary text-primary rounded-full px-3 py-0.5 text-sm whitespace-nowrap" style="margin-right:4px;">Insights</span>
              `.trim();
              btn.addEventListener('click', () => navigateToResult(item));
            }

            li.appendChild(btn);
            ul.appendChild(li);
          });

          resultsDiv.appendChild(ul);
          resultsDiv.classList.add('open');
        }
      } catch (error) {
        if (error.name === 'AbortError') {
          return;
        }
        resultsDiv.innerHTML = '<div class="no-results" style="color: #dc3545;">Error performing search. Please try again.</div>';
        resultsDiv.classList.add('open');
      }
    };

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      // If there are any results, navigate to the first one on Enter
      if (currentResults.length > 0) {
        navigateToResult(currentResults[0]);
        return;
      }
    });

    searchInput.addEventListener('input', function () {
      const query = this.value.trim();
      if (searchTimeout) {
        clearTimeout(searchTimeout);
      }

      if (!query) {
        resultsDiv.innerHTML = '';
        resultsDiv.classList.remove('open');
        currentResults = [];
        return;
      }

      searchTimeout = setTimeout(() => {
        performSearch(query);
      }, 500);
    });
  };

  setupSearch(
    document.getElementById('navSearchForm'),
    document.getElementById('navSearchInput'),
    document.getElementById('nav-search-results'),
  );

  setupSearch(
    document.getElementById('searchForm'),
    document.getElementById('searchInput') || document.getElementById('search-box'),
    document.getElementById('results'),
  );

  setupSearch(
    document.getElementById('homeSearchForm'),
    document.getElementById('homeSearchInput'),
    document.getElementById('home-search-results'),
  );

  const eventSelector = document.getElementById('event-selector');
  if (eventSelector) {
    eventSelector.addEventListener('change', function () {
      const query = this.value ? `?event=${encodeURIComponent(this.value)}` : '';
      window.location.href = `/events${query}`;
    });
  }

  const getNormalizedPath = () => {
    const rawPath = (window.location.pathname || '/').trim();
    if (!rawPath || rawPath === '/') {
      return '/';
    }
    return rawPath.endsWith('/') ? rawPath.slice(0, -1) : rawPath;
  };

  const pagePath = getNormalizedPath();

  // Helper function to escape HTML
  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
});
