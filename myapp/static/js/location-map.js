(() => {
  'use strict';
  const dialog = document.getElementById('fs-location-dialog');
  if (!dialog) {
    return;
  }
  const byId = (id) => document.getElementById(id);
  const status = byId('fs-map-status');
  const list = byId('fs-map-list');
  let map,
    layer,
    leafletPromise,
    focusId,
    setId,
    opener,
    requestVersion = 0;
  let pins = [];
  const node = (tag, text, className) => {
    const el = document.createElement(tag);
    if (text !== undefined) {
      el.textContent = text;
    }
    if (className) {
      el.className = className;
    }
    return el;
  };
  function loadLeaflet() {
    if (window.L) {
      return Promise.resolve();
    }
    if (leafletPromise) {
      return leafletPromise;
    }
    const link = node('link');
    link.rel = 'stylesheet';
    link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
    document.head.append(link);
    leafletPromise = new Promise((resolve, reject) => {
      const script = node('script');
      script.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
      script.onload = resolve;
      script.onerror = () => {
        script.remove();
        link.remove();
        leafletPromise = null;
        reject(
          new Error('Nie udało się wczytać mapy. Sprawdź połączenie i spróbuj ponownie.')
        );
      };
      document.head.append(script);
    });
    return leafletPromise;
  }
  async function ensureMap() {
    await loadLeaflet();
    if (!map) {
      map = L.map('fs-location-map').setView([52.1, 19.4], 6);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      }).addTo(map);
      layer = L.layerGroup().addTo(map);
    }
    map.invalidateSize();
  }
  function fit() {
    map?.invalidateSize();
    if (pins.length === 1) {
      map.setView(pins[0].getLatLng(), 15);
    } else if (pins.length) {
      map.fitBounds(L.latLngBounds(pins.map((p) => p.getLatLng())), {
        padding: [35, 35],
        maxZoom: 15,
      });
    } else {
      map?.setView([52.1, 19.4], 6);
    }
  }
  function detail(point) {
    const box = node('div', undefined, 'fs-popup');
    box.append(node('strong', point.name), node('div', point.address || 'Brak adresu'));
    (point.jobs || []).forEach((job) => {
      const link = node('a', `${job.date.split('-').reverse().join('.')} · ${job.equipment}`);
      link.href = job.url;
      box.append(link);
    });
    return box;
  }
  function render(points) {
    layer.clearLayers();
    pins = [];
    list.replaceChildren();
    for (const point of points) {
      const card = node('section', undefined, 'fs-map-card');
      card.append(node('strong', point.name), node('p', point.address || 'Brak adresu'));
      let marker;
      if (Number.isFinite(point.latitude) && Number.isFinite(point.longitude)) {
        marker = L.marker([point.latitude, point.longitude], {
          icon: L.divIcon({
            className: 'fs-pin' + (point.id === Number(focusId) ? ' fs-pin-focus' : ''),
            iconSize: [22, 22],
            iconAnchor: [11, 22],
          }),
          title: point.name,
        });
        marker.bindPopup(detail(point)).addTo(layer);
        pins.push(marker);
        const show = node('button', 'Pokaż pinezkę');
        show.type = 'button';
        show.onclick = () => {
          map.setView(marker.getLatLng(), 16);
          marker.openPopup();
        };
        card.append(show);
        const near = node('button', 'Serwisy w pobliżu');
        near.type = 'button';
        near.onclick = () => {
          focusId = point.id;
          showUpcoming(true);
        };
        card.append(near);
        if (point.distance_km !== undefined) {
          card.append(
            node(
              'p',
              point.distance_km.toLocaleString('pl-PL', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              }) + ' km'
            )
          );
        }
        if (point.source !== 'klient') {
          card.append(node('p', 'Lokalizacja: ' + point.source));
        }
      } else {
        card.append(node('p', 'Brak zapisanej lokalizacji', 'fs-map-missing'));
        const show = node('button', 'Sprawdź adres klienta');
        show.type = 'button';
        show.onclick = () => {
          focusId = point.id;
          showClient(false);
        };
        card.append(show);
      }
      (point.jobs || []).forEach((job) => {
        const a = node('a', `${job.date.split('-').reverse().join('.')} · ${job.equipment}`);
        a.href = job.url;
        card.append(a);
      });
      list.append(card);
    }
    if (!points.length) {
      list.append(node('p', 'Brak serwisów spełniających te warunki.'));
    }
    fit();
    if (points.length === 1 && pins.length) {
      pins[0].openPopup();
    }
  }
  async function fetchData(url) {
    const response = await fetch(url, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    });
    if (response.redirected) {
      throw new Error('Sesja wygasła. Zaloguj się ponownie.');
    }
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || 'Nie udało się pobrać lokalizacji.');
    }
    return data;
  }
  async function showClient(geocode) {
    const version = ++requestVersion;
    status.textContent = geocode ? 'Wyszukiwanie adresu…' : 'Wczytywanie lokalizacji…';
    byId('fs-map-geocode').hidden = true;
    byId('fs-map-upcoming').disabled = false;
    try {
      const [point] = await Promise.all([
        fetchData(`/api/locations/client/${focusId}${geocode ? '?geocode=1' : ''}`),
        ensureMap(),
      ]);
      if (version !== requestVersion || !dialog.open) {
        return;
      }
      byId('fs-location-title').textContent = point.name;
      render([point]);
      const missing = point.latitude === null;
      status.textContent = missing ? 'Brak lokalizacji. Wyszukaj po adresie.' : point.address;
      byId('fs-map-geocode').hidden = !missing;
    } catch (error) {
      if (version === requestVersion) {
        status.textContent = error.message;
      }
    }
  }
  async function showUpcoming(nearby = false) {
    const version = ++requestVersion;
    status.textContent = nearby
      ? 'Wyszukiwanie serwisów w promieniu 30 km…'
      : 'Wczytywanie serwisów…';
    byId('fs-map-upcoming').disabled = !focusId;
    byId('fs-map-geocode').hidden = true;
    try {
      const [data] = await Promise.all([
        fetchData(
          '/api/locations/upcoming' +
            (nearby
              ? '?near_client=' + encodeURIComponent(focusId)
              : setId
                ? '?set_id=' + encodeURIComponent(setId)
                : '')
        ),
        ensureMap(),
      ]);
      if (version !== requestVersion || !dialog.open) {
        return;
      }
      byId('fs-location-title').textContent = data.center
        ? 'W pobliżu · ' + data.center.name
        : data.set_name
          ? 'Serwisy · ' + data.set_name
          : 'Mapa serwisów';
      render(data.clients);
      if (data.center) {
        const origin = [data.center.latitude, data.center.longitude];
        const circle = L.circle(origin, {
          radius: 30000,
          color: '#764ba2',
          weight: 1,
          fillOpacity: 0.04,
        }).addTo(layer);
        const center = L.marker(origin, {
          icon: L.divIcon({
            className: 'fs-pin fs-pin-focus',
            iconSize: [22, 22],
            iconAnchor: [11, 22],
          }),
          title: data.center.name,
        })
          .bindPopup(detail(data.center))
          .addTo(layer);
        pins.push(center);
        map.fitBounds(circle.getBounds(), { padding: [20, 20] });
      }
      status.textContent = `${data.jobs_count} serwisów · ${data.clients.length} klientów${data.center ? ' · do 30 km w linii prostej' : ''} · od ${data.today.split('-').reverse().join('.')}${data.missing_count ? ' · pominięto bez lokalizacji: ' + data.missing_count : ''}`;
    } catch (error) {
      if (version === requestVersion) {
        status.textContent = error.message;
      }
    }
  }
  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-map-client],[data-map-upcoming]');
    if (!button) {
      return;
    }
    event.preventDefault();
    opener = button;
    focusId = button.dataset.mapClient;
    setId = button.dataset.mapSet || '';
    if (!dialog.open) {
      dialog.showModal();
    }
    list.replaceChildren();
    layer?.clearLayers();
    pins = [];
    byId('fs-map-upcoming').textContent = 'Serwisy w pobliżu';
    byId('fs-map-upcoming').disabled = !focusId;
    if (focusId) {
      showClient(false);
    } else {
      showUpcoming();
    }
  });
  byId('fs-map-close').onclick = () => dialog.close();
  dialog.addEventListener('close', () => {
    ++requestVersion;
    opener?.focus();
  });
  byId('fs-map-expand').onclick = () => {
    const expanded = dialog.classList.toggle('fs-expanded');
    byId('fs-map-expand').textContent = expanded ? 'Zmniejsz mapę' : 'Powiększ mapę';
    byId('fs-map-expand').setAttribute('aria-pressed', String(expanded));
    setTimeout(fit, 80);
  };
  byId('fs-map-fit').onclick = fit;
  byId('fs-map-upcoming').onclick = () => {
    if (focusId) {
      showUpcoming(true);
    }
  };
  byId('fs-map-geocode').onclick = () => showClient(true);
  window.addEventListener('resize', () => {
    if (dialog.open) {
      map?.invalidateSize();
    }
  });
})();
