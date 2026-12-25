'use strict';
const $ = (id) => document.getElementById(id);
const escapeHtml = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]
  );
let view = 'sets',
  id = null,
  page = 1,
  generation = 0,
  query = '',
  allJobs = false,
  busy = false,
  pendingJob = null;
const jobCache = new Map();
const money = (v) =>
  new Intl.NumberFormat('pl-PL', { style: 'currency', currency: 'PLN' }).format(Number(v));
const date = (v) =>
  v ? new Date(v + 'T12:00:00').toLocaleDateString('pl-PL') : 'Bez terminu';
async function api(path, options = {}) {
  const response = await fetch('/mobile/api/' + path, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...options,
    headers: {
      'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]').content,
      ...options.headers,
    },
  });
  if (
    response.status === 401 ||
    (response.redirected && new URL(response.url).pathname === '/login')
  ) {
    location.replace('/login?next=%2Fmobile%2F');
    throw new Error('Zaloguj się ponownie.');
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error || 'Nie udało się pobrać danych. Spróbuj ponownie.');
  }
  return body;
}
function error(message) {
  $('error').textContent = message;
  $('error').hidden = false;
}
function toast(message) {
  $('toast').textContent = message;
  $('toast').hidden = false;
  setTimeout(() => ($('toast').hidden = true), 6500);
}
function clientCard(c) {
  return `<article class="card"><span class="tag">KLIENT #${c.id}</span><h2>${escapeHtml(c.name)}</h2><p class="muted">${escapeHtml(c.address || 'Brak adresu')}</p><div class="card-footer"><a class="secondary" href="#client/${c.id}">Karta klienta ↗</a><a class="secondary" href="#photos/${c.id}">Zdjęcia</a></div></article>`;
}
function jobCard(j) {
  jobCache.set(j.id, j);
  return `<article class="card" id="job-${j.id}"><div class="row"><span class="tag ${j.completed ? 'done' : ''}">${j.completed ? 'ZAKOŃCZONY' : 'DO WYKONANIA'}</span><span class="meta">${date(j.date)} ${escapeHtml(j.time)}</span></div><h2><a href="#client/${j.client.id}">${escapeHtml(j.client.name)}</a></h2><p class="muted">${escapeHtml(j.client.address)}</p><p>${escapeHtml(j.equipment)}<br><span class="muted">${escapeHtml(j.service)}</span></p><div class="row"><strong>${money(j.cost)}</strong><a class="meta" href="${escapeHtml(j.details)}">Szczegóły / uwagi ↗</a></div><div class="card-footer"><a class="secondary" href="#photos/${j.client.id}">Zdjęcia</a>${j.completed ? '' : `<button class="primary" data-complete="${j.id}">Zakończ ✓</button>`}</div></article>`;
}
function renderItems(data, append) {
  let html;
  if (view === 'sets') {
    html = data.items
      .map(
        (s) =>
          `<a class="card" style="display:block" href="#set/${s.id}"><div class="row"><span class="number">◇</span><span class="tag ${s.completed ? 'done' : ''}">${s.completed ? 'ZAKOŃCZONY' : 'ZESTAW'}</span></div><h2>${escapeHtml(s.name)}</h2><div class="row"><span class="meta">${date(s.date)}</span><strong>Otwórz trasę →</strong></div></a>`
      )
      .join('');
  } else if (view === 'clients') {
    html = data.items.map(clientCard).join('');
  } else if (view === 'photos') {
    html = data.items
      .map(
        (p) =>
          `<button class="photo" data-photo="${escapeHtml(p.url)}" aria-label="Powiększ zdjęcie klienta"><img loading="lazy" src="${escapeHtml(p.url)}" alt="Zdjęcie klienta ${escapeHtml(p.date.slice(0, 10))}"></button>`
      )
      .join('');
  } else {
    html = data.items.map(jobCard).join('');
  }
  if (!append) {
    $('content').innerHTML = '';
  }
  $('content').className = view === 'photos' ? 'gallery' : '';
  $('content').insertAdjacentHTML(
    'beforeend',
    html ||
      (!append
        ? '<div class="empty">Brak wyników.<br>Odśwież dane lub zmień wyszukiwanie.</div>'
        : '')
  );
  $('more').hidden = !data.more;
}
async function load(append = false) {
  const serial = ++generation;
  $('error').hidden = true;
  $('more').disabled = true;
  if (!append) {
    $('content').innerHTML = '<div class="loading"></div><div class="loading"></div>';
    page = 1;
    jobCache.clear();
  }
  const p = new URLSearchParams({
    page: String(page),
    q: query,
    status: allJobs ? 'all' : 'open',
  });
  let path = {
    sets: 'sets',
    jobs: 'jobs',
    clients: 'clients',
    set: `sets/${id}`,
    client: `clients/${id}`,
    photos: `clients/${id}/photos`,
  }[view];
  if (!path) {
    $('content').innerHTML = '';
    return;
  }
  try {
    const data = await api(path + '?' + p);
    if (serial !== generation) {
      return;
    }
    if (view === 'set') {
      $('title').textContent = data.name;
      $('subtitle').textContent = 'Kolejność z zestawu · trasa obejmuje niezakończone serwisy';
      $('actions').innerHTML =
        `<a class="back" href="#sets">← Wszystkie zestawy</a><div class="route"><h2>Twoja trasa</h2><p>${escapeHtml(data.start ? 'Start: ' + data.start : 'Start: bieżąca lokalizacja w Google Maps')}<br>${escapeHtml(data.end ? 'Koniec: ' + data.end : 'Koniec: ostatni klient')}</p><button class="primary wide" id="route-button">Otwórz w Google Maps ↗</button><div id="route-links"></div></div>`;
    }
    if (view === 'client') {
      const c = data.client;
      $('title').textContent = c.name;
      $('subtitle').textContent = c.address;
      const phone = c.phone.replace(/[^+0-9]/g, '');
      $('actions').innerHTML =
        `<a class="back" href="#clients">← Klienci</a><div class="card"><div class="card-footer">${phone ? `<a class="primary" href="tel:${phone}">Zadzwoń</a>` : ''}<a class="secondary" href="#photos/${c.id}">Galeria zdjęć</a></div>${c.description ? `<p>${escapeHtml(c.description)}</p>` : ''}</div><div class="eyebrow">HISTORIA I PLANOWANE SERWISY</div>`;
    }
    renderItems(data, append);
  } catch (e) {
    if (serial === generation) {
      if (!append) {
        $('content').innerHTML = '';
      }
      error(e.message);
      if (append) {
        page--;
      }
    }
  } finally {
    if (serial === generation) {
      $('more').disabled = false;
    }
  }
}
function navigate() {
  const parts = location.hash.slice(1).split('/');
  view = ['sets', 'jobs', 'clients', 'set', 'client', 'photos', 'account'].includes(parts[0])
    ? parts[0]
    : 'sets';
  id = /^\d+$/.test(parts[1] || '') ? Number(parts[1]) : null;
  if (['set', 'client', 'photos'].includes(view) && !id) {
    location.hash = 'sets';
    return;
  }
  query = '';
  $('search').value = '';
  $('actions').innerHTML = '';
  $('content').className = '';
  $('more').hidden = true;
  $('title').textContent = {
    sets: 'Zestawy i trasy',
    jobs: 'Serwisy',
    clients: 'Klienci',
    photos: 'Galeria klienta',
    account: 'Twoje konto',
    set: 'Zestaw',
    client: 'Klient',
  }[view];
  $('subtitle').textContent =
    {
      sets: 'Wybierz zestaw i ruszaj do klientów.',
      jobs: 'Szybki dostęp do wizyt i zakończenia serwisu.',
      clients: 'Wszystkie informacje pod ręką.',
      photos: 'Zdjęcia zapisane w Flashserwis.',
      account: 'Flashserwis · wersja mobilna 1.0',
    }[view] || '';
  $('search-box').hidden = !['clients', 'jobs'].includes(view);
  $('account').hidden = view !== 'account';
  document
    .querySelectorAll('[data-tab]')
    .forEach((a) =>
      a.classList.toggle(
        'active',
        a.dataset.tab === ({ set: 'sets', client: 'clients', photos: 'clients' }[view] || view)
      )
    );
  if (view === 'jobs') {
    $('actions').innerHTML =
      `<div class="filters"><button class="secondary" id="toggle-status">${allJobs ? 'Wszystkie serwisy' : 'Do wykonania'} ▾</button></div>`;
  }
  if (view === 'photos') {
    $('actions').innerHTML = `<a class="back" href="#client/${id}">← Karta klienta</a>`;
  }
  window.scrollTo(0, 0);
  load();
}
window.addEventListener('hashchange', navigate);
window.addEventListener('online', () => {
  document.querySelector('.live').textContent = '● Online';
  load();
});
window.addEventListener('offline', () => {
  document.querySelector('.live').textContent = '○ Offline';
  error('Brak internetu. Zmiany nie będą zapisywane do czasu odzyskania połączenia.');
});
let debounce;
$('search').addEventListener('input', () => {
  query = $('search').value;
  ++generation;
  clearTimeout(debounce);
  debounce = setTimeout(() => load(), 300);
});
$('refresh').onclick = () => load();
$('more').onclick = () => {
  page++;
  load(true);
};
document.addEventListener('click', async (e) => {
  const complete = e.target.closest('[data-complete]');
  if (complete) {
    pendingJob = jobCache.get(Number(complete.dataset.complete));
    $('confirm-name').textContent =
      pendingJob.client.name + ' · ' + pendingJob.equipment + ' · ' + date(pendingJob.date);
    $('confirm').showModal();
  }
  const photo = e.target.closest('[data-photo]');
  if (photo) {
    $('full-photo').src = photo.dataset.photo;
    $('lightbox').showModal();
  }
  if (e.target.id === 'toggle-status') {
    allJobs = !allJobs;
    e.target.textContent = (allJobs ? 'Wszystkie serwisy' : 'Do wykonania') + ' ▾';
    load();
  }
  if (e.target.id === 'route-button') {
    const routeSet = id;
    e.target.disabled = true;
    try {
      const data = await api(`sets/${routeSet}/route`);
      if (view !== 'set' || id !== routeSet) {
        return;
      }
      $('route-links').innerHTML =
        data.segments
          .map(
            (s, i) =>
              `<a class="primary wide" href="${escapeHtml(s.url)}">${data.segments.length === 1 ? 'Uruchom trasę' : 'Odcinek ' + (i + 1) + ' z ' + data.segments.length} ↗</a>`
          )
          .join('') +
        (data.segments.length > 1
          ? '<p>Po dojechaniu do końca odcinka wróć tutaj i otwórz następny.</p>'
          : '');
      if (data.segments.length === 1) {
        location.href = data.segments[0].url;
      }
    } catch (err) {
      error(err.message);
    } finally {
      e.target.disabled = false;
    }
  }
});
$('close-photo').onclick = () => $('lightbox').close();
$('confirm-save').onclick = async () => {
  if (busy || !pendingJob) {
    return;
  }
  busy = true;
  $('confirm-save').disabled = true;
  try {
    const result = await api(`jobs/${pendingJob.id}/complete`, { method: 'POST' });
    $('confirm').close();
    toast(result.message);
    await load();
  } catch (e) {
    $('confirm').close();
    error(
      e.message +
        ' Jeśli połączenie się urwało, sprawdź status serwisu przyciskiem odświeżania.'
    );
  } finally {
    busy = false;
    $('confirm-save').disabled = false;
    pendingJob = null;
  }
};
navigate();
