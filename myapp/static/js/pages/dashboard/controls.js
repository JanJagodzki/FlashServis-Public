import {
  API_DATA,
  API_COUNTIES,
  API_BORDERS,
  API_ROUTE,
  API_ADD,
  API_START,
  API_CLIENT_LATEST,
  el,
  state,
  updateFuel,
  map,
  boundaryLayer,
  escapeHtml,
  hasSet,
  validCoords,
  dateRangeLabel,
  setStatus,
  routeStops,
  computeNearby,
  drawBorders,
  redraw,
} from './map.js?v=1';

// Lekki puls wykonywany co 850 ms na Canvas, zamiast ciągłej animacji CSS
// setek osobnych elementów DOM.
window.setInterval(() => {
  if (document.hidden || !state.overdueMarkers.length || hasSet()) {
    return;
  }
  state.overduePulseLarge = !state.overduePulseLarge;
  const radius = state.overduePulseLarge ? 10 : 7.5;
  const opacity = state.overduePulseLarge ? 0.7 : 0.98;
  state.overdueMarkers.forEach((marker) => {
    marker.setRadius(radius);
    marker.setStyle({ fillOpacity: opacity, weight: state.overduePulseLarge ? 3 : 2 });
  });
}, 850);

const updateCounties = (counties) => {
  const current = el.county.value;
  el.county.innerHTML =
    '<option value="">Wszystkie powiaty</option>' +
    (counties || [])
      .map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`)
      .join('');
  el.county.disabled = !el.voivodeship.value;
  if ([...el.county.options].some((option) => option.value === current)) {
    el.county.value = current;
  }
};

const loadCounties = async () => {
  const selectedVoivodeship = el.voivodeship.value;
  if (!selectedVoivodeship) {
    updateCounties([]);
    return;
  }

  const currentCounty = el.county.value;
  const url = new URL(API_COUNTIES, window.location.origin);
  url.searchParams.set('voivodeship', selectedVoivodeship);
  try {
    const response = await fetch(url, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
      signal: state.dataAbortController.signal,
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    updateCounties(Array.isArray(data.counties) ? data.counties : []);
    if ([...el.county.options].some((option) => option.value === currentCounty)) {
      el.county.value = currentCounty;
    }
  } catch (error) {
    console.error('Nie udało się wczytać powiatów:', error);
    updateCounties([]);
    setStatus('Nie udało się wczytać listy powiatów.', 'warning');
  }
};

const loadBorders = async () => {
  state.borders = null;
  boundaryLayer.clearLayers();
  if (!el.voivodeship.value) {
    return;
  }
  const url = new URL(API_BORDERS, window.location.origin);
  url.searchParams.set('voivodeship', el.voivodeship.value);
  try {
    const response = await fetch(url, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    state.borders = data;
    drawBorders();
    if (data.warning) {
      setStatus(data.warning, 'warning');
    }
  } catch (error) {
    console.warn(error);
  }
};

const loadRoad = async () => {
  const points = routeStops();
  const token = ++state.routeToken;
  state.routeGeometry = points;
  state.routeDistance = null;
  updateFuel();
  state.routeDuration = null;
  redraw({ fit: true });
  if (points.length < 2) {
    setStatus(
      points.length === 1
        ? 'Trasa ma tylko jeden poprawny punkt.'
        : 'Brak poprawnych punktów do wyznaczenia trasy.',
      'warning'
    );
    return;
  }
  setStatus('Dopasowuję trasę do dróg…');
  try {
    const response = await fetch(API_ROUTE, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        points: points.map(([latitude, longitude]) => ({ latitude, longitude })),
      }),
    });
    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    if (token !== state.routeToken || !hasSet()) {
      return;
    }
    state.routeGeometry = data.geometry || points;
    state.routeDistance = data.distance_km;
    updateFuel();
    state.routeDuration = data.duration_minutes;
    redraw({ fit: true });
    setStatus(
      `Trasa: ${Number(data.distance_km).toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} km · około ${data.duration_minutes} min`,
      'success'
    );
  } catch (error) {
    if (token !== state.routeToken || !hasSet()) {
      return;
    }
    console.warn(error);
    state.routeGeometry = points;
    redraw({ fit: true });
    setStatus('OSRM nie odpowiedział. Pokazuję prostą linię między punktami.', 'warning');
  }
};

const updateSetMode = () => {
  const setMode = hasSet();
  el.setToolbar.classList.toggle('visible', setMode);
  el.openSet.disabled = !setMode || !state.selectedSet?.details_url;
  el.printKp.disabled = !setMode || !state.selectedSet?.print_kp_url;
  el.setName.textContent = setMode
    ? `${state.selectedSet?.name || 'Zestaw'}${state.selectedSet?.execution_date ? ` · ${state.selectedSet.execution_date}` : ''}`
    : '';
};

const loadData = async () => {
  if (el.dateFrom.value && el.dateTo.value && el.dateTo.value < el.dateFrom.value) {
    setStatus('Data „do” nie może być wcześniejsza niż data „od”.', 'error');
    return;
  }

  if (state.dataAbortController) {
    state.dataAbortController.abort();
  }
  state.dataAbortController = new AbortController();

  el.refresh.disabled = true;
  setStatus('Wczytywanie serwisów…');
  const url = new URL(API_DATA, window.location.origin);
  if (el.voivodeship.value) {
    url.searchParams.set('voivodeship', el.voivodeship.value);
  }
  if (el.county.value) {
    url.searchParams.set('county', el.county.value);
  }
  if (el.dateFrom.value) {
    url.searchParams.set('date_from', el.dateFrom.value);
  }
  if (el.dateTo.value) {
    url.searchParams.set('date_to', el.dateTo.value);
  }
  url.searchParams.set('status', 'open');
  if (hasSet()) {
    url.searchParams.set('set_id', el.set.value);
  }
  try {
    const response = await fetch(url, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    state.services = data.services || data.pool_clients || data.clients || [];
    state.route = data.route_clients || [];
    state.candidates = data.candidates || data.candidate_clients || [];
    state.selectedSet = data.selected_set || data.set || null;
    state.nearby = [];
    state.routeGeometry = [];
    state.routeDistance = null;
    updateFuel();
    state.routeDuration = null;
    updateSetMode();
    if (hasSet()) {
      await loadRoad();
    } else {
      state.routeToken += 1;
      redraw({ fit: true });
      const onMap =
        data.counts?.on_map ??
        data.counts?.pool_on_map ??
        state.services.filter(validCoords).length;
      setStatus(`${onMap} serwisów · ${dateRangeLabel()}`, 'success');
    }
  } catch (error) {
    if (error?.name === 'AbortError') {
      return;
    }
    console.error(error);
    setStatus(error.message || 'Nie udało się pobrać danych.', 'error');
  } finally {
    el.refresh.disabled = false;
    requestAnimationFrame(() => map.invalidateSize());
  }
};

const setStartPoint = async () => {
  const query = el.startInput.value.trim();
  if (!query) {
    state.customStart = null;
    localStorage.removeItem('plannerStartPoint:' + document.body.dataset.user);
    if (hasSet()) {
      await loadRoad();
    } else {
      redraw({ fit: true });
    }
    setStatus(
      'Usunięto własne miejsce startowe. Zestaw użyje swojego zapisanego startu, jeśli go ma.',
      'success'
    );
    return;
  }
  el.startButton.disabled = true;
  setStatus('Szukam miejsca startowego…');
  try {
    const response = await fetch(API_START, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ query }),
    });
    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    state.customStart = data.start_point;
    localStorage.setItem(
      'plannerStartPoint:' + document.body.dataset.user,
      JSON.stringify(state.customStart)
    );
    if (hasSet()) {
      await loadRoad();
    } else {
      redraw({ fit: true });
    }
    setStatus(`Miejsce startowe ustawione: ${data.start_point.label}`, 'success');
  } catch (error) {
    console.error(error);
    setStatus(error.message || 'Nie udało się ustawić startu.', 'error');
  } finally {
    el.startButton.disabled = false;
  }
};

const addClients = async (items) => {
  if (!hasSet() || !items.length) {
    return;
  }
  const clientIds = [...new Set(items.map((item) => Number(item.client_id)).filter(Boolean))];
  const jobIds = [
    ...new Set(
      items
        .flatMap((item) => item.assignable_job_ids || [])
        .map(Number)
        .filter(Boolean)
    ),
  ];
  setStatus(`Dodaję ${clientIds.length} klienta/klientów…`);
  try {
    const response = await fetch(API_ADD, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        set_id: Number(el.set.value),
        client_ids: clientIds,
        job_ids: jobIds,
      }),
    });
    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    await loadData();
    setStatus(
      `Dodano ${data.added_clients} klienta/klientów i ${data.updated_jobs} serwisów.`,
      'success'
    );
  } catch (error) {
    console.error(error);
    setStatus(error.message || 'Nie udało się dodać klienta.', 'error');
  }
};

const closeJobModal = () => {
  el.jobModal.hidden = true;
  el.jobModalBody.innerHTML = '';
};

const openLatestJob = async (clientId) => {
  el.jobModal.hidden = false;
  el.jobModalTitle.textContent = 'Najnowszy serwis klienta';
  el.jobModalBody.innerHTML =
    '<div class="job-modal-loading"><i class="fas fa-spinner fa-spin mr-2"></i>Wczytywanie…</div>';
  try {
    const url = new URL(API_CLIENT_LATEST, window.location.origin);
    url.searchParams.set('client_id', clientId);
    const infoResponse = await fetch(url, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    });
    const info = await infoResponse.json();
    if (!infoResponse.ok || !info.success) {
      throw new Error(info.error || `HTTP ${infoResponse.status}`);
    }
    el.jobModalTitle.textContent = `${info.client_name} · ${info.scheduled_date || 'bez daty'}`;
    const previewResponse = await fetch(info.preview_url, {
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      cache: 'no-store',
    });
    if (!previewResponse.ok) {
      throw new Error(`Nie udało się otworzyć wpisu ServiceJob (${previewResponse.status}).`);
    }
    el.jobModalBody.innerHTML = await previewResponse.text();
  } catch (error) {
    console.error(error);
    el.jobModalBody.innerHTML = `<div class="job-modal-loading" data-look="color-b42318">${escapeHtml(error.message || 'Błąd wczytywania serwisu.')}</div>`;
  }
};

try {
  const savedStart = JSON.parse(
    localStorage.getItem('plannerStartPoint:' + document.body.dataset.user) || 'null'
  );
  if (validCoords(savedStart)) {
    state.customStart = savedStart;
    el.startInput.value = savedStart.label || '';
  }
} catch (_) {
  localStorage.removeItem('plannerStartPoint:' + document.body.dataset.user);
}

el.refresh.addEventListener('click', async () => Promise.all([loadData(), loadBorders()]));
el.voivodeship.addEventListener('change', async () => {
  el.county.value = '';
  updateCounties([]);
  await loadCounties();
  await Promise.all([loadData(), loadBorders()]);
});
el.county.addEventListener('change', async () => {
  await loadData();
  drawBorders();
});
let dateReloadTimer = null;
const reloadAfterDateChange = () => {
  window.clearTimeout(dateReloadTimer);
  dateReloadTimer = window.setTimeout(loadData, 220);
};
el.dateFrom.addEventListener('change', reloadAfterDateChange);
el.dateTo.addEventListener('change', reloadAfterDateChange);
el.set.addEventListener('change', loadData);
el.startButton.addEventListener('click', setStartPoint);
el.startInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    setStartPoint();
  }
});

document.querySelectorAll('[data-radius]').forEach((button) => {
  button.addEventListener('click', () => {
    state.radius = Number(button.dataset.radius);
    document
      .querySelectorAll('[data-radius]')
      .forEach((item) =>
        item.classList.toggle('active', Number(item.dataset.radius) === state.radius)
      );
    computeNearby();
    redraw({ fit: false });
    setStatus(`Do ${state.radius} km od trasy: ${state.nearby.length} serwisów`, 'success');
  });
});

document.addEventListener('click', (event) => {
  const addButton = event.target.closest('[data-popup-add]');
  if (addButton) {
    const item = state.nearby.find(
      (candidate) => Number(candidate.client_id) === Number(addButton.dataset.popupAdd)
    );
    if (item) {
      addClients([item]);
    }
    return;
  }
  const clientButton = event.target.closest('[data-client-latest]');
  if (clientButton) {
    openLatestJob(Number(clientButton.dataset.clientLatest));
    return;
  }
  if (event.target.closest('[data-close-job-modal]')) {
    closeJobModal();
  }
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !el.jobModal.hidden) {
    closeJobModal();
  }
});

el.openSet.addEventListener('click', () => {
  if (state.selectedSet?.details_url) {
    window.location.href = state.selectedSet.details_url;
  }
});
el.printKp.addEventListener('click', () => {
  if (state.selectedSet?.print_kp_url) {
    window.open(state.selectedSet.print_kp_url, '_blank', 'noopener');
  }
});

Promise.all([loadCounties(), loadData(), loadBorders()]);
