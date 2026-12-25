const API_DATA = '/api/planner/data';
const API_COUNTIES = '/api/planner/counties';
const API_BORDERS = '/api/planner/borders';
const API_ROUTE = '/api/planner/road-route';
const API_ADD = '/api/planner/add-to-set';
const API_START = '/api/planner/geocode-start';
const API_CLIENT_LATEST = '/api/planner/client-latest';

const byId = (id) => document.getElementById(id);
const el = {
  voivodeship: byId('voivodeship-select'),
  county: byId('county-select'),
  dateFrom: byId('date-from'),
  dateTo: byId('date-to'),
  startInput: byId('start-point-input'),
  startButton: byId('start-point-button'),
  set: byId('set-select'),
  refresh: byId('refresh-button'),
  setToolbar: byId('set-toolbar'),
  setName: byId('selected-set-name'),
  openSet: byId('open-set-button'),
  printKp: byId('print-kp-button'),
  counters: byId('map-counters'),
  status: byId('map-status'),
  jobModal: byId('job-modal'),
  jobModalTitle: byId('job-modal-title'),
  jobModalBody: byId('job-modal-body'),
};

const state = {
  services: [],
  route: [],
  candidates: [],
  nearby: [],
  selectedSet: null,
  customStart: null,
  routeGeometry: [],
  routeDistance: null,
  routeDuration: null,
  radius: 25,
  routeToken: 0,
  borders: null,
  dataAbortController: null,
  overdueMarkers: [],
  overduePulseLarge: false,
};

let petrolPrice = null,
  petrolRequest = null;
async function updateFuel() {
  const consumption = byId('route-fuel-l100'),
    output = byId('route-fuel-cost'),
    source = byId('route-fuel-source');
  const value = Number(consumption.value);
  if (
    state.routeDistance === null ||
    consumption.value === '' ||
    !Number.isFinite(value) ||
    value < 0
  ) {
    output.textContent = '';
    return;
  }
  if (!petrolPrice) {
    output.textContent = 'Pobieranie ceny Pb95…';
    if (!petrolRequest) {
      petrolRequest = fetch('/api/fuel-price').then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.ok) {
          throw Error();
        }
        return data.quote;
      });
    }
    try {
      petrolPrice = await petrolRequest;
    } catch (error) {
      output.textContent = 'Cena Pb95 chwilowo niedostępna';
      petrolRequest = null;
      return;
    }
  }
  if (state.routeDistance === null) {
    output.textContent = '';
    return;
  }
  const actual = Number(consumption.value);
  if (consumption.value === '' || !Number.isFinite(actual) || actual < 0) {
    output.textContent = '';
    return;
  }
  output.textContent =
    'Benzyna: ' +
    (((state.routeDistance * actual) / 100) * petrolPrice.price).toLocaleString('pl-PL', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }) +
    ' zł';
  source.replaceChildren();
  const link = document.createElement('a');
  link.href = petrolPrice.url;
  link.target = '_blank';
  link.rel = 'noopener';
  link.textContent =
    petrolPrice.kind +
    ': ' +
    petrolPrice.price.toLocaleString('pl-PL', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }) +
    ' zł/l · ' +
    petrolPrice.date +
    ' · ' +
    petrolPrice.source;
  source.append(link);
}
byId('route-fuel-l100').addEventListener('input', updateFuel);

const map = L.map('service-map', {
  zoomControl: true,
  preferCanvas: true,
  zoomAnimation: false,
  fadeAnimation: false,
  markerZoomAnimation: false,
}).setView([52.05, 19.2], 6);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

map.createPane('boundaryPane');
map.getPane('boundaryPane').style.zIndex = 330;
map.createPane('routePane');
map.getPane('routePane').style.zIndex = 430;
map.createPane('servicePane');
map.getPane('servicePane').style.zIndex = 520;
map.createPane('routeStopPane');
map.getPane('routeStopPane').style.zIndex = 610;

const boundaryLayer = L.layerGroup().addTo(map);
// Wszystkie serwisy są rysowane na jednym płótnie Canvas.
// Dzięki temu nie ma klastrów, a setki punktów nie tworzą setek ciężkich elementów HTML.
const serviceRenderer = L.canvas({ padding: 0.35, tolerance: 5 });
const serviceLayer = L.layerGroup().addTo(map);
const nearbyLayer = L.layerGroup().addTo(map);
const routeLayer = L.layerGroup().addTo(map);
const routeStopsLayer = L.layerGroup().addTo(map);

const escapeHtml = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (character) =>
      ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
      })[character]
  );

const normalise = (value) =>
  String(value || '')
    .toLocaleLowerCase('pl')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/^\s*(wojewodztwo|woj\.|powiat|pow\.|miasto|m\.)\s*[:\-]?\s*/i, '')
    .replace(/[\s_-]+/g, ' ')
    .trim();

const hasSet = () => Boolean(Number(el.set.value || 0));
const validCoords = (item) => {
  const rawLat = item?.latitude;
  const rawLon = item?.longitude;
  if (
    rawLat === null ||
    rawLat === undefined ||
    rawLat === '' ||
    rawLon === null ||
    rawLon === undefined ||
    rawLon === ''
  ) {
    return false;
  }
  const lat = Number(rawLat);
  const lon = Number(rawLon);
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lon) &&
    lat >= 47 &&
    lat <= 57 &&
    lon >= 12 &&
    lon <= 26
  );
};
const pointOf = (item) => [Number(item.latitude), Number(item.longitude)];
const currentStart = () => state.customStart || state.selectedSet?.start_point || null;

const todayIso = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
};

const rawServiceDate = (item) => {
  const direct = item?.service_date || item?.scheduled_date || item?.date_from;
  if (direct) {
    return String(direct).slice(0, 10);
  }

  const dates = (item?.services || [])
    .map((service) => String(service?.date || '').slice(0, 10))
    .filter((value) => /^\d{4}-\d{2}-\d{2}$/.test(value))
    .sort();

  return dates[0] || '';
};

const serviceDate = (item) => rawServiceDate(item) || 'Brak daty';

const serviceTiming = (item) => {
  const value = rawServiceDate(item);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return { key: 'no-date', color: '#64748b', className: 'service-no-date' };
  }

  const today = todayIso();
  if (value < today) {
    return { key: 'overdue', color: '#dc2626', className: 'service-overdue' };
  }
  if (value > today) {
    return { key: 'upcoming', color: '#16a34a', className: 'service-upcoming' };
  }
  return { key: 'today', color: '#d97706', className: 'service-today' };
};

const dateRangeLabel = () => {
  const from = el.dateFrom.value;
  const to = el.dateTo.value;
  if (!from && !to) {
    return 'Wszystkie niezrobione';
  }
  if (from && to) {
    return `${from} do ${to}`;
  }
  if (from) {
    return `Od ${from}`;
  }
  return `Do ${to}`;
};

const setStatus = (message, kind = '') => {
  const icon =
    kind === 'success'
      ? 'fa-circle-check'
      : kind === 'warning'
        ? 'fa-triangle-exclamation'
        : kind === 'error'
          ? 'fa-circle-xmark'
          : 'fa-spinner fa-spin';
  el.status.className = `map-status ${kind}`.trim();
  el.status.innerHTML = `<i class="fas ${icon}"></i><span>${escapeHtml(message)}</span>`;
};

const popupHtml = (item, canAdd = false) => `
  <div class="popup-title">${escapeHtml(item.name)}</div>
  <div class="popup-text">
    ${escapeHtml(item.address || item.city || 'Brak adresu')}<br>
    Serwis: ${escapeHtml(serviceDate(item))}
  </div>
  <div class="popup-actions">
    <button class="client-latest-button" type="button" data-client-latest="${item.client_id}">Klient</button>
    ${canAdd ? `<button type="button" data-popup-add="${item.client_id}">Dodaj</button>` : ''}
  </div>`;

const routeIcon = (number) =>
  L.divIcon({
    className: '',
    html: `<div class="route-marker">${number}</div>`,
    iconSize: [38, 38],
    iconAnchor: [19, 19],
    popupAnchor: [0, -20],
  });
const startIcon = () =>
  L.divIcon({
    className: '',
    html: '<div class="start-marker"><i class="fas fa-flag-checkered"></i></div>',
    iconSize: [40, 40],
    iconAnchor: [20, 20],
    popupAnchor: [0, -21],
  });

const uniquePoints = (points) => {
  const seen = new Set();
  return points.filter((point) => {
    if (!Number.isFinite(point[0]) || !Number.isFinite(point[1])) {
      return false;
    }
    const key = `${point[0].toFixed(6)}|${point[1].toFixed(6)}`;
    if (seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
};

const routeStops = () => {
  const points = [];
  const start = currentStart();
  if (validCoords(start)) {
    points.push(pointOf(start));
  }
  state.route.filter(validCoords).forEach((item) => points.push(pointOf(item)));
  return uniquePoints(points);
};

const distanceKm = (a, b) => {
  const rad = (value) => (value * Math.PI) / 180;
  const dLat = rad(b[0] - a[0]);
  const dLon = rad(b[1] - a[1]);
  const lat1 = rad(a[0]);
  const lat2 = rad(b[0]);
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.min(1, Math.sqrt(h)));
};

const pointToSegmentKm = (point, start, end) => {
  const reference = (point[0] * Math.PI) / 180;
  const xScale = 111.32 * Math.cos(reference);
  const yScale = 110.574;
  const px = point[1] * xScale,
    py = point[0] * yScale;
  const ax = start[1] * xScale,
    ay = start[0] * yScale;
  const bx = end[1] * xScale,
    by = end[0] * yScale;
  const dx = bx - ax,
    dy = by - ay;
  const length = dx * dx + dy * dy;
  const t =
    length === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / length));
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
};

const pointToLineKm = (point, line) => {
  if (!line.length) {
    return Infinity;
  }
  if (line.length === 1) {
    return distanceKm(point, line[0]);
  }
  let minimum = Infinity;
  for (let i = 1; i < line.length; i += 1) {
    minimum = Math.min(minimum, pointToSegmentKm(point, line[i - 1], line[i]));
  }
  return minimum;
};

const computeNearby = () => {
  if (!hasSet()) {
    state.nearby = [];
    return;
  }
  const line = state.routeGeometry.length >= 2 ? state.routeGeometry : routeStops();
  state.nearby = state.candidates
    .filter(validCoords)
    .map((item) => ({ ...item, distance_km: pointToLineKm(pointOf(item), line) }))
    .filter((item) => item.distance_km <= state.radius)
    .sort((a, b) => a.distance_km - b.distance_km || a.name.localeCompare(b.name, 'pl'));
};

const fitPoints = (points) => {
  const valid = uniquePoints(points);
  if (!valid.length) {
    return;
  }
  if (valid.length === 1) {
    map.setView(valid[0], 13);
  } else {
    map.fitBounds(L.latLngBounds(valid), { padding: [55, 55], maxZoom: 12 });
  }
};

const drawBorders = () => {
  boundaryLayer.clearLayers();
  if (!state.borders) {
    return;
  }
  const selectedCounty = normalise(el.county.value);
  const counties = L.geoJSON(
    state.borders.counties || { type: 'FeatureCollection', features: [] },
    {
      pane: 'boundaryPane',
      style: (feature) => {
        const selected =
          selectedCounty && normalise(feature?.properties?.name) === selectedCounty;
        return {
          color: selected ? '#173b9a' : '#64748b',
          weight: selected ? 4 : 1.4,
          opacity: selected ? 0.95 : 0.65,
          fillColor: selected ? '#2f67df' : '#8da2bf',
          fillOpacity: selected ? 0.1 : 0.025,
        };
      },
      onEachFeature: (feature, layer) =>
        layer.bindTooltip(feature?.properties?.name || 'Powiat', {
          sticky: true,
          direction: 'top',
        }),
    }
  ).addTo(boundaryLayer);
  const voivodeship = L.geoJSON(
    state.borders.voivodeship || { type: 'FeatureCollection', features: [] },
    {
      pane: 'boundaryPane',
      style: {
        color: '#173b9a',
        weight: 3,
        opacity: 0.9,
        fillColor: '#2f67df',
        fillOpacity: 0.035,
      },
    }
  ).addTo(boundaryLayer);
  if (!hasSet()) {
    if (selectedCounty) {
      let selectedLayer = null;
      counties.eachLayer((layer) => {
        if (normalise(layer.feature?.properties?.name) === selectedCounty) {
          selectedLayer = layer;
        }
      });
      if (selectedLayer) {
        map.fitBounds(selectedLayer.getBounds(), { padding: [40, 40] });
      }
    } else if (voivodeship.getLayers().length) {
      map.fitBounds(voivodeship.getBounds(), { padding: [40, 40] });
    }
  }
};

const drawStartMarker = () => {
  const start = currentStart();
  if (!validCoords(start)) {
    return;
  }
  L.marker(pointOf(start), {
    pane: 'routeStopPane',
    icon: startIcon(),
    title: start.label || 'Miejsce startowe',
  })
    .bindPopup(
      `<div class="popup-title">${escapeHtml(start.label || 'Miejsce startowe')}</div>`
    )
    .addTo(routeStopsLayer);
};

const drawServices = () => {
  state.overdueMarkers = [];
  const duplicateCounts = new Map();

  const spreadDuplicatePoint = (item) => {
    const [lat, lon] = pointOf(item);
    const key = `${lat.toFixed(5)}|${lon.toFixed(5)}`;
    const index = duplicateCounts.get(key) || 0;
    duplicateCounts.set(key, index + 1);
    if (index === 0) {
      return [lat, lon];
    }

    // Kilka rekordów może mieć współrzędne środka tej samej miejscowości.
    const ring = Math.floor((index - 1) / 8) + 1;
    const angle = ((index - 1) % 8) * (Math.PI / 4);
    const distance = 0.00022 * ring;
    return [
      lat + Math.sin(angle) * distance,
      lon + (Math.cos(angle) * distance) / Math.max(0.45, Math.cos((lat * Math.PI) / 180)),
    ];
  };

  state.services.filter(validCoords).forEach((item) => {
    const timing = serviceTiming(item);
    const marker = L.circleMarker(spreadDuplicatePoint(item), {
      pane: 'servicePane',
      renderer: serviceRenderer,
      radius: timing.key === 'overdue' ? 7.5 : 6.5,
      color: '#ffffff',
      weight: 2,
      opacity: 1,
      fillColor: timing.color,
      fillOpacity: 0.96,
      bubblingMouseEvents: false,
    });

    marker.bindTooltip(`${item.name} · ${serviceDate(item)}`, {
      direction: 'top',
      opacity: 0.96,
    });
    marker.bindPopup(popupHtml(item), { maxWidth: 330 });
    marker.addTo(serviceLayer);

    if (timing.key === 'overdue') {
      state.overdueMarkers.push(marker);
    }
  });
};

const drawRoute = () => {
  const geometry = state.routeGeometry.length >= 2 ? state.routeGeometry : routeStops();
  if (geometry.length >= 2) {
    L.polyline(geometry, {
      pane: 'routePane',
      color: '#fff',
      weight: 13,
      opacity: 0.96,
      lineCap: 'round',
      lineJoin: 'round',
      interactive: false,
    }).addTo(routeLayer);
    L.polyline(geometry, {
      pane: 'routePane',
      color: '#2457d6',
      weight: 7,
      opacity: 1,
      lineCap: 'round',
      lineJoin: 'round',
      interactive: false,
    }).addTo(routeLayer);
  }
  drawStartMarker();
  state.route.filter(validCoords).forEach((item) => {
    L.marker(pointOf(item), {
      pane: 'routeStopPane',
      icon: routeIcon(item.position),
      title: `${item.position}. ${item.name}`,
    })
      .bindPopup(popupHtml(item))
      .addTo(routeStopsLayer);
  });
};

const drawNearby = () => {
  state.nearby.forEach((item) => {
    L.circleMarker(pointOf(item), {
      pane: 'servicePane',
      radius: 10,
      color: '#fff',
      weight: 3,
      fillColor: '#138a58',
      fillOpacity: 1,
    })
      .bindTooltip(`${item.name} · ${item.distance_km.toFixed(2)} km`, { direction: 'top' })
      .bindPopup(popupHtml(item, true))
      .addTo(nearbyLayer);
  });
};

const updateLegend = () => {
  byId('legend-route').hidden = !hasSet();
  byId('legend-start').hidden = !validCoords(currentStart());
  byId('legend-stop').hidden = !hasSet();
  byId('legend-near').hidden = !hasSet();
  byId('legend-upcoming').hidden = hasSet();
  byId('legend-today').hidden = hasSet();
  byId('legend-overdue').hidden = hasSet();
  byId('legend-no-date').hidden = hasSet();
};

const renderCounters = () => {
  if (hasSet()) {
    const distance =
      state.routeDistance === null
        ? 'brak'
        : `${Number(state.routeDistance).toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} km`;
    el.counters.innerHTML = `
      <div class="counter-chip"><i class="fas fa-location-dot"></i><b>${state.route.filter(validCoords).length}</b> punktów</div>
      <div class="counter-chip"><i class="fas fa-circle-plus"></i><b>${state.nearby.length}</b> do dodania</div>
      <div class="counter-chip"><i class="fas fa-road"></i><b>${escapeHtml(distance)}</b></div>`;
  } else {
    const visibleServices = state.services.filter(validCoords);
    const overdue = visibleServices.filter(
      (item) => serviceTiming(item).key === 'overdue'
    ).length;
    const upcoming = visibleServices.filter(
      (item) => serviceTiming(item).key === 'upcoming'
    ).length;
    el.counters.innerHTML = `
      <div class="counter-chip"><i class="fas fa-screwdriver-wrench"></i><b>${visibleServices.length}</b> serwisów</div>
      <div class="counter-chip"><i class="fas fa-calendar-days"></i><b>${escapeHtml(dateRangeLabel())}</b></div>
      <div class="counter-chip"><i class="fas fa-triangle-exclamation"></i><b>${overdue}</b> po terminie</div>
      <div class="counter-chip"><i class="fas fa-circle-check"></i><b>${upcoming}</b> przyszłych</div>`;
  }
};

const redraw = ({ fit = false } = {}) => {
  state.overdueMarkers = [];
  serviceLayer.clearLayers();
  nearbyLayer.clearLayers();
  routeLayer.clearLayers();
  routeStopsLayer.clearLayers();
  if (hasSet()) {
    computeNearby();
    drawRoute();
    drawNearby();
    if (fit) {
      fitPoints(routeStops());
    }
  } else {
    drawServices();
    drawStartMarker();
    if (fit && !el.voivodeship.value) {
      const points = state.services.filter(validCoords).map(pointOf);
      if (validCoords(currentStart())) {
        points.push(pointOf(currentStart()));
      }
      fitPoints(points);
    }
  }
  updateLegend();
  renderCounters();
};

export {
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
};
