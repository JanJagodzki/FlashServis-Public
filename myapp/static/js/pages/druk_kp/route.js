(() => {
  const setId = parseInt(document.getElementById('kp-data').dataset.setId, 10);
  const startInput = document.getElementById('start-point');
  const sortBtn = document.getElementById('btn-sort-drive');
  const routeBtn = document.getElementById('btn-build-route');

  // ładuj ostatnio użyty start z localStorage (wygodniej)
  startInput.value =
    startInput.value ||
    localStorage.getItem('kp_start_point:' + document.body.dataset.user) ||
    '';
  const startChoices = document.getElementById('route-start-choices');
  startInput.addEventListener('input', () => {
    startChoices.replaceChildren();
    startChoices.hidden = true;
    routeBtn.disabled = true;
  });

  const tbody = document.querySelector('table tbody');
  const getRows = () => Array.from(tbody.querySelectorAll('tr[data-job-id]'));

  // Reorder w DOM wg kolejności job_id
  function reorderTableByJobIds(orderIds) {
    const map = new Map();
    getRows().forEach((tr) => map.set(parseInt(tr.dataset.jobId, 10), tr));
    orderIds.forEach((id) => {
      const tr = map.get(id);
      if (tr) {
        tbody.appendChild(tr);
      } // przenosi na koniec, tworzy nową kolejność
    });
  }

  async function sortDrive() {
    const start = (startInput.value || '').trim();
    if (!start) {
      alert('Podaj punkt startowy.');
      startInput.focus();
      return;
    }
    localStorage.setItem('kp_start_point:' + document.body.dataset.user, start);

    sortBtn.disabled = true;
    sortBtn.textContent = 'Sortuję…';

    try {
      const res = await fetch(`/zestawy/${setId}/sort_drive`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          start,
          csrf: document.getElementById('kp-data').dataset.routeCsrf,
          start_choice: startChoices.querySelector('input:checked')?.value || '',
          loop: document.getElementById('loop-back').checked,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `HTTP ${res.status}`);
      }
      if (data.needs_start_choice) {
        startChoices.replaceChildren();
        const title = document.createElement('div');
        title.textContent = 'Wybierz adres startowy';
        title.className = 'font-weight-bold mb-2';
        startChoices.append(title);
        data.choices.forEach((choice) => {
          const label = document.createElement('label');
          label.style.cssText = 'display:flex;align-items:center;gap:10px;margin:8px 0';
          const radio = document.createElement('input');
          radio.type = 'radio';
          radio.name = 'route-start-choice';
          radio.value = choice.token;
          radio.style.cssText = 'width:18px;height:18px;accent-color:#4930b5';
          const text = document.createElement('span');
          text.textContent = choice.label;
          label.append(radio, text);
          startChoices.append(label);
        });
        startChoices.hidden = false;
        return;
      }
      const orderIds = data.order.map((x) => x.job_id);
      reorderTableByJobIds(orderIds);
      routeBtn.disabled = false;
      alert('Kolejność przejazdu zapisana.');
    } catch (e) {
      console.error(e);
      alert(e.message || 'Nie udało się obliczyć trasy. Spróbuj ponownie.');
    } finally {
      sortBtn.disabled = false;
      sortBtn.textContent = '↕ Sortuj trasę';
    }
  }

  function buildRoute() {
    const start = (startInput.value || '').trim();
    if (!start) {
      alert('Podaj punkt startowy.');
      return;
    }
    const selectedDay = document.getElementById('route-day')?.value;
    const rows = getRows().filter(
      (row) => !selectedDay || row.dataset.planDay === selectedDay
    );
    const waypoints = rows
      .map((tr) => tr.dataset.waypoint)
      .filter(Boolean)
      .filter((point, i, all) => i === 0 || point !== all[i - 1]);

    if (waypoints.length === 0) {
      alert('Brak punktów do trasy.');
      return;
    }

    // Google Maps (web) ma limit ~25 punktów: origin + destination + waypoints ≤ 25.
    // Robimy pętle po segmentach jeśli > 23 waypointy.
    const MAX_WAYPOINTS = 23; // bez origin/destination
    const chunks = [];
    for (let i = 0; i < waypoints.length; i += MAX_WAYPOINTS) {
      chunks.push(waypoints.slice(i, i + MAX_WAYPOINTS));
    }

    // Pętla domknięta: kończymy w origin
    const openInNewTab = (origin, dest, wps) => {
      const u = new URL('https://www.google.com/maps/dir/');
      u.searchParams.set('api', '1');
      u.searchParams.set('travelmode', 'driving');
      u.searchParams.set('origin', origin);
      u.searchParams.set('destination', dest);
      if (wps && wps.length) {
        u.searchParams.set('waypoints', wps.join('|'));
      }
      window.open(u.toString(), '_blank');
    };

    if (chunks.length === 1) {
      openInNewTab(start, start, chunks[0]); // jedna karta, pętla start→...→start
    } else {
      // Kolejne segmenty kontynuują trasę od końca poprzedniego.
      if (
        !confirm(`Trasa ma ${waypoints.length} punktów. Otworzyć w ${chunks.length} kartach?`)
      ) {
        return;
      }
      chunks.forEach((chunk, index) => {
        const origin = index === 0 ? start : chunks[index - 1].at(-1);
        const last = index === chunks.length - 1;
        openInNewTab(origin, last ? start : chunk.at(-1), last ? chunk : chunk.slice(0, -1));
      });
    }
  }

  sortBtn?.addEventListener('click', sortDrive);
  routeBtn?.addEventListener('click', buildRoute);
})();

document.addEventListener('click', async (e) => {
  const kpBtn = e.target.closest('[data-action="kp-one"]');
  if (!kpBtn) {
    return;
  }

  e.preventDefault();
  const jobId = kpBtn.dataset.jobId;
  const kpEl = document.getElementById('kpModal');
  if (!kpEl) {
    return;
  }
  const body = kpEl.querySelector('.modal-body');
  body.innerHTML = '<div class="p-4 text-center">Ładowanie…</div>';
  showAppModal(kpEl);

  try {
    const res = await fetch(`/service_jobs/${jobId}/kp_modal`);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    body.innerHTML = await res.text();

    const root = body.querySelector('#kp-root');
    const tbody = body.querySelector('#kpBody');
    const total = body.querySelector('#kp-total');
    const addBtn = body.querySelector('#kp-add');
    const save = body.querySelector('#kp-save');

    const recalc = () => {
      const sum = [...tbody.querySelectorAll('input[name="kp_price"]')].reduce(
        (s, inp) => s + (parseFloat((inp.value || '0').toString().replace(',', '.')) || 0),
        0
      );
      total.textContent = sum.toFixed(2);
    };

    const addRow = (name = '', price = '0.00') => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><input class="form-control" name="kp_name" value="${name}"></td>
        <td>
          <div class="input-group">
            <input class="form-control text-end" name="kp_price" value="${(+price || 0).toFixed(2)}">
            <span class="input-group-text">PLN</span>
          </div>
        </td>
        <td class="text-end">
          <button type="button" class="btn btn-sm btn-outline-danger" data-action="kp-remove">🗑️</button>
        </td>`;
      tbody.appendChild(tr);
    };

    // start: policz sumę
    recalc();

    // delegacja zdarzeń
    tbody.addEventListener('input', (ev) => {
      if (ev.target.name === 'kp_price') {
        recalc();
      }
    });
    tbody.addEventListener('click', (ev) => {
      if (ev.target.closest('[data-action="kp-remove"]')) {
        ev.target.closest('tr')?.remove();
        recalc();
      }
    });
    addBtn?.addEventListener('click', () => {
      addRow();
    });

    save?.addEventListener('click', async () => {
      const jobId = root.dataset.jobId;
      const lines = [...tbody.querySelectorAll('tr')]
        .map((tr) => ({
          name: tr.querySelector('input[name="kp_name"]')?.value?.trim() || '',
          price:
            parseFloat(
              (tr.querySelector('input[name="kp_price"]')?.value || '0')
                .toString()
                .replace(',', '.')
            ) || 0,
        }))
        .filter((l) => l.name.length > 0);

      const payload = { service_lines: lines }; // update_service_job to obsłuży i przeliczy cost
      const resp = await fetch(`/service_jobs/${jobId}/update`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (resp.ok) {
        alert('✅ Zapisane');
        recalc();
        hideAppModal(kpEl);
        location.reload();
      } else {
        alert('❌ Błąd zapisu');
      }
    });
  } catch (err) {
    body.innerHTML =
      '<div class="p-4 text-danger text-center">Błąd ładowania modala KP.</div>';
  }
});
