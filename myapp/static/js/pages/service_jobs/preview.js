document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.preview-service-job');
  if (!btn) {
    return;
  }

  const jobId = btn.dataset.jobId;
  const modalBody = document.querySelector('#serviceJobModal .modal-body');
  modalBody.innerHTML = '<div class="p-4 text-center">Ładowanie...</div>';
  fsShowServiceJobModal();

  try {
    // 1) Pobierz HTML podglądu serwisu
    const res = await fetch(`/service_jobs/${jobId}/preview`);
    if (!res.ok) {
      throw new Error(`Nie udało się pobrać podglądu (HTTP ${res.status}).`);
    }
    const html = await res.text();
    modalBody.innerHTML = html;
    (() => {
      const box = document.querySelector('#serviceJobModal .modal-body #clientHistory');
      if (!box) {
        return;
      } // jeśli w podglądzie nie wstawiono sekcji historii
      const cid = box.dataset.clientId;
      const tbody = box.querySelector('#clientHistoryBody');

      const esc = (s) =>
        (s ?? '').replace(
          /[&<>"']/g,
          (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m]
        );
      const fmt = (v) =>
        new Intl.NumberFormat('pl-PL', {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        }).format(Number(v || 0));

      fetch(`/client/${cid}/history_json`)
        .then((r) => r.json())
        .then(({ items }) => {
          tbody.innerHTML = '';
          if (!items?.length) {
            tbody.innerHTML =
              '<tr><td colspan="6" class="text-center text-muted">Brak historii.</td></tr>';
            return;
          }
          items.forEach((it, i) => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
          <td>${i + 1}</td>
          <td>${esc(it.date || '')}</td>
          <td>${esc(it.name || '')}</td>
          <td>${it.visit ? 'tak' : 'nie'}</td>
          <td class="text-end">${fmt(it.cost)} PLN</td>
          <td>${esc(it.notes || '')}</td>
        `;
            tbody.appendChild(tr);
          });
        })
        .catch(() => {
          tbody.innerHTML =
            '<tr><td colspan="6" class="text-center text-danger">Błąd ładowania historii.</td></tr>';
        });
    })();
    const recalcSchemaTotal = () => {
      const modalBody = document.querySelector('#serviceJobModal .modal-body');
      if (!modalBody) {
        return;
      }
      const inputs = [...modalBody.querySelectorAll('#schemaBody .schema-child-price')];
      const total = inputs.reduce((s, inp) => {
        const v = (inp.value ?? inp.textContent ?? '').toString().replace(',', '.');
        return s + (parseFloat(v) || 0);
      }, 0);

      const parentPrice = modalBody.querySelector('.schema-parent-price');
      if (parentPrice) {
        parentPrice.value = total.toFixed(2);
      }

      const costEl = modalBody.querySelector('#job-cost-display');
      if (costEl) {
        costEl.textContent = `${total.toFixed(2)} PLN`;
      }
    };
    window.recalcSchemaTotal = recalcSchemaTotal;

    // Dodanie nowego WIERSZA do schematu (pusty)
    const addSchemaRow = () => {
      const modalBody = document.querySelector('#serviceJobModal .modal-body');
      const tbody = modalBody.querySelector('#schemaBody');
      if (!tbody) {
        return;
      }
      const tr = document.createElement('tr');
      tr.className = 'schema-child-row';
      tr.innerHTML = `
    <td><input class="form-control schema-child-name" value=""></td>
    <td>
      <div class="input-group">
        <input class="form-control text-end schema-child-price" value="0.00">
        <span class="input-group-text">PLN</span>
        <button type="button" class="btn btn-outline-danger btn-sm schema-remove">Usuń</button>
      </div>
    </td>`;
      tbody.appendChild(tr);
      tr.querySelector('.schema-child-price').addEventListener('input', recalcSchemaTotal);
      recalcSchemaTotal();
    };

    (function () {
      const modalBody = document.querySelector('#serviceJobModal .modal-body');
      const schemaBody = modalBody.querySelector('#schemaBody');
      const linesBody = modalBody.querySelector('#serviceLinesTableBody'); // może nie istnieć

      // helper: odblokuj wiersz schematu + dołóż "Usuń" obok PLN
      function upgradeSchemaRow(tr) {
        const nameInput = tr.querySelector('.schema-child-name');
        const priceInput = tr.querySelector('.schema-child-price');
        if (nameInput) {
          nameInput.classList.remove('form-control-plaintext');
          nameInput.classList.add('form-control');
          nameInput.removeAttribute('readonly');
        }
        if (priceInput) {
          priceInput.classList.remove('form-control-plaintext');
          priceInput.classList.add('form-control', 'text-end');
          priceInput.removeAttribute('readonly');
          priceInput.addEventListener('input', recalcSchemaTotal);
        }
        const group = tr.querySelector('.input-group');
        if (group && !group.querySelector('.schema-remove')) {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'btn btn-outline-danger btn-sm schema-remove';
          btn.textContent = 'Usuń';
          group.appendChild(btn);
        }
      }

      // na start: odblokuj wszystkie wiersze schematu
      if (schemaBody) {
        schemaBody.querySelectorAll('tr.schema-child-row').forEach(upgradeSchemaRow);
      }
      recalcSchemaTotal();

      // delegacja: kliknięcia w całym modalBody
      modalBody.addEventListener('click', (ev) => {
        if (ev.target.closest('#copy-schema-btn')) {
          if (linesBody) {
            const tr = document.createElement('tr');
            tr.innerHTML = `
          <td><input type="text" class="form-control schema-child-name" name="line_name" placeholder="Nazwa usługi"></td>
          <td>
            <div class="input-group">
              <input type="number" step="0.01" class="form-control text-end schema-child-price" name="line_price" value="0.00">
              <span class="input-group-text">PLN</span>
              <button type="button" class="btn btn-outline-danger btn-sm" data-action="remove-line">Usuń</button>
            </div>
          </td>`;
            linesBody.appendChild(tr);
          } else {
            addSchemaRow();
          }
        }

        // ➕ dodatkowy przycisk do schematu (jeśli masz #schema-add-row)
        if (ev.target.closest('#schema-add-row')) {
          addSchemaRow();
        }

        // 🗑️ usuwanie z obu tabel
        if (
          ev.target.closest('.schema-remove') ||
          ev.target.closest('[data-action="remove-line"]')
        ) {
          ev.target.closest('tr')?.remove();
          recalcSchemaTotal();
        }
      });

      // input: przeliczanie sumy dla obu tabel
      modalBody.addEventListener('input', (ev) => {
        if (
          ev.target.matches('#schemaBody .schema-child-price') ||
          ev.target.matches('#serviceLinesTableBody input[name="line_price"]')
        ) {
          recalcSchemaTotal();
        }
      });
    })();

    // start: przelicz raz
    recalcSchemaTotal();

    // 2) Odnajdź elementy "Kolejny serwis"
    const completedChk = modalBody.querySelector('#job-completed');
    const nextSection = modalBody.querySelector('#nextServiceSection');
    const schedChk = modalBody.querySelector('#schedule-next-service');
    const typeSelect = modalBody.querySelector('#next-service-type');
    const intervalSelect = modalBody.querySelector('#next-service-interval');
    const dateInput = modalBody.querySelector('#next-service-date');

    // pokaż/ukryj sekcję "Kolejny serwis"
    if (completedChk && nextSection) {
      const toggleNext = () => {
        nextSection.style.display = completedChk.checked ? 'block' : 'none';
      };
      completedChk.addEventListener('change', toggleNext);
      toggleNext();
    }

    // pokaż/ukryj opcje planowania
    if (schedChk) {
      const opts = modalBody.querySelector('#next-schedule-options');
      const toggleOpts = () => {
        opts.style.display = schedChk.checked ? 'block' : 'none';
      };
      schedChk.addEventListener('change', toggleOpts);
      toggleOpts();
    }

    // 3) Ustawianie i aktualizacja interwału + daty
    if (typeSelect && typeSelect.options.length && intervalSelect && dateInput) {
      const updateDateFromInterval = () => {
        const baseStr = modalBody.querySelector('#job-date')?.value;
        const baseDate = baseStr ? new Date(baseStr) : new Date();
        const nd = new Date(baseDate);
        nd.setMonth(nd.getMonth() + parseInt(intervalSelect.value, 10));
        dateInput.value = nd.toISOString().slice(0, 10);
      };

      typeSelect.addEventListener('change', () => {
        const opt = typeSelect.selectedOptions[0];
        const interval = parseInt(opt.getAttribute('data-interval'), 10) || 0;
        intervalSelect.value = interval;
        updateDateFromInterval();
      });

      intervalSelect.addEventListener('change', updateDateFromInterval);

      // inicjalne wywołanie
      typeSelect.dispatchEvent(new Event('change'));
    }

    // 4) Obsługa przycisku "Zapisz wszystko"
    const saveBtn = modalBody.querySelector('#save-btn');
    if (saveBtn) {
      saveBtn.addEventListener('click', async () => {
        // podstawowe pola
        const notes = modalBody.querySelector('#job-notes')?.value || '';
        const date = modalBody.querySelector('#job-date')?.value || '';
        const start = modalBody.querySelector('#job-start')?.value || '';
        const end = modalBody.querySelector('#job-end')?.value || '';
        const visit = modalBody.querySelector('#job-visit')?.checked || false;
        const completed = completedChk?.checked || false;

        // linie serwisowe
        const rows = [...modalBody.querySelectorAll('#schemaBody tr.schema-child-row')];
        const serviceLines = rows
          .map((row) => {
            const nameEl = row.querySelector('.schema-child-name');
            const priceEl = row.querySelector('.schema-child-price');
            const name = (nameEl?.value || nameEl?.textContent || '').trim();
            const price =
              parseFloat(
                (priceEl?.value || priceEl?.textContent || '0').toString().replace(',', '.')
              ) || 0;
            return { name, price };
          })
          .filter((l) => l.name.length > 0);

        // planowanie kolejnego
        const scheduleNext = schedChk?.checked || false;

        const payload = {
          notes,
          scheduled_date: date,
          start_time: start,
          end_time: end,
          visit_scheduled: visit,
          service_completed: completed,
          service_lines: serviceLines, // ⬅️ dokładnie to, co jest w schemacie
          schedule_next_service: scheduleNext,
        };

        if (scheduleNext) {
          payload.next_service_type = typeSelect.value;
          payload.next_service_interval = parseInt(intervalSelect.value, 10) || 0;
          payload.next_service_date = dateInput.value || '';
          payload.next_service_notes =
            modalBody.querySelector('#next-service-notes')?.value || '';
        }
        const setIdEl = modalBody.querySelector('#job-set');
        payload.set_id = setIdEl && setIdEl.value ? parseInt(setIdEl.value, 10) : null;
        const upd = await fetch(`/service_jobs/${jobId}/update`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });

        if (upd.ok) {
          alert('✅ Zapisane');
          location.reload();
        } else {
          const failure = await upd.json().catch(() => ({}));
          alert(failure.error || '❌ Błąd zapisu');
        }
      });
    }

    // 5) Pokaż modal
    fsShowServiceJobModal();
  } catch (err) {
    modalBody.innerHTML = '<div class="p-4 text-danger text-center" role="alert"></div>';
    modalBody.firstElementChild.textContent = err.message || 'Błąd ładowania danych.';
  }
});

// funkcja dodająca nowy wiersz do tabeli schematów
// ... (Twoje istniejące JS)
// ZAMIANA istniejącej addServiceRow na tę wersję:
// ZAMIANA: celujemy w tbody wewnątrz modala
