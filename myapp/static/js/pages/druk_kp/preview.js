document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.preview-service-job');
  if (!btn) {
    return;
  }
  e.preventDefault();

  const jobId = btn.dataset.jobId;
  const modalEl = document.getElementById('serviceJobModal');
  if (!modalEl) {
    return;
  }
  const modalBody = modalEl.querySelector('.modal-body');
  modalBody.innerHTML = '<div class="p-4 text-center">Ładowanie…</div>';
  showAppModal(modalEl);

  try {
    // 1) Załaduj HTML podglądu
    const res = await fetch(`/service_jobs/${jobId}/preview`);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    modalBody.innerHTML = await res.text();

    // 2) Historia klienta (dokładnie tak jak w service_jobs)
    (() => {
      const box = modalBody.querySelector('#clientHistory');
      if (!box) {
        return;
      }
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
            <td>${esc(it.notes || '')}</td>`;
            tbody.appendChild(tr);
          });
        })
        .catch(() => {
          tbody.innerHTML =
            '<tr><td colspan="6" class="text-center text-danger">Błąd ładowania historii.</td></tr>';
        });
    })();

    // 3) „Odblokuj” schemat jak w service_jobs (editable + przyciski Usuń) i licz sumę
    const recalcSchemaTotal = () => {
      const inputs = [...modalBody.querySelectorAll('#schemaBody .schema-child-price')];
      const total = inputs.reduce((s, inp) => {
        const v = (inp.value ?? inp.textContent ?? '0').toString().replace(',', '.');
        return s + (parseFloat(v) || 0);
      }, 0);
      const costEl = modalBody.querySelector('#job-cost-display');
      if (costEl) {
        costEl.textContent = `${total.toFixed(2)} PLN`;
      }
    };
    const upgradeSchemaRow = (tr) => {
      const name = tr.querySelector('.schema-child-name');
      const price = tr.querySelector('.schema-child-price');
      if (name) {
        name.classList.remove('form-control-plaintext');
        name.classList.add('form-control');
        name.removeAttribute('readonly');
      }
      if (price) {
        price.classList.remove('form-control-plaintext');
        price.classList.add('form-control', 'text-end');
        price.removeAttribute('readonly');
        price.addEventListener('input', recalcSchemaTotal);
      }
      const grp = tr.querySelector('.input-group');
      if (grp && !grp.querySelector('.schema-remove')) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn btn-outline-danger btn-sm schema-remove';
        btn.textContent = 'Usuń';
        grp.appendChild(btn);
      }
    };
    const schemaBody = modalBody.querySelector('#schemaBody');
    if (schemaBody) {
      schemaBody.querySelectorAll('tr.schema-child-row').forEach(upgradeSchemaRow);
    }
    modalBody.addEventListener('click', (ev) => {
      if (ev.target.closest('.schema-remove')) {
        ev.target.closest('tr')?.remove();
        recalcSchemaTotal();
      }
    });
    modalBody.addEventListener('input', (ev) => {
      if (ev.target.matches('#schemaBody .schema-child-price')) {
        recalcSchemaTotal();
      }
    });
    recalcSchemaTotal();

    // 4) Sekcja „Kolejny serwis” (jak w service_jobs)
    const completedChk = modalBody.querySelector('#job-completed');
    const nextSection = modalBody.querySelector('#nextServiceSection');
    const schedChk = modalBody.querySelector('#schedule-next-service');
    const typeSelect = modalBody.querySelector('#next-service-type');
    const intervalSelect = modalBody.querySelector('#next-service-interval');
    const dateInput = modalBody.querySelector('#next-service-date');

    if (completedChk && nextSection) {
      const toggleNext = () => {
        nextSection.style.display = completedChk.checked ? 'block' : 'none';
      };
      completedChk.addEventListener('change', toggleNext);
      toggleNext();
    }
    if (schedChk) {
      const opts = modalBody.querySelector('#next-schedule-options');
      const toggle = () => {
        if (opts) {
          opts.style.display = schedChk.checked ? 'block' : 'none';
        }
      };
      schedChk.addEventListener('change', toggle);
      toggle();
    }
    if (typeSelect && intervalSelect && dateInput) {
      const updateDate = () => {
        const baseStr = modalBody.querySelector('#job-date')?.value;
        const base = baseStr ? new Date(baseStr) : new Date();
        const nd = new Date(base);
        nd.setMonth(nd.getMonth() + parseInt(intervalSelect.value || '0', 10));
        dateInput.value = nd.toISOString().slice(0, 10);
      };
      typeSelect.addEventListener('change', () => {
        const iv =
          parseInt(typeSelect.selectedOptions[0]?.getAttribute('data-interval') || '0', 10) ||
          0;
        intervalSelect.value = iv;
        updateDate();
      });
      intervalSelect.addEventListener('change', updateDate);
      typeSelect.dispatchEvent(new Event('change'));
    }

    const saveBtn = modalBody.querySelector('#save-btn');
    if (saveBtn) {
      saveBtn.addEventListener('click', async () => {
        const notes = modalBody.querySelector('#job-notes')?.value || '';
        const date = modalBody.querySelector('#job-date')?.value || '';
        const start = modalBody.querySelector('#job-start')?.value || '';
        const end = modalBody.querySelector('#job-end')?.value || '';
        const visit = modalBody.querySelector('#job-visit')?.checked || false;
        const completed = completedChk?.checked || false;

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

        const sched = schedChk?.checked || false;
        const payload = {
          notes,
          scheduled_date: date,
          start_time: start,
          end_time: end,
          visit_scheduled: visit,
          service_completed: completed,
          service_lines: serviceLines,
          schedule_next_service: sched,
        };
        if (sched) {
          payload.next_service_type = typeSelect?.value;
          payload.next_service_interval = parseInt(intervalSelect?.value || '0', 10) || 0;
          payload.next_service_date = dateInput?.value || '';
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
          alert('❌ Błąd zapisu');
        }
      });
    }
  } catch (err) {
    modalBody.innerHTML =
      '<div class="p-4 text-danger text-center">Błąd ładowania danych.</div>';
  }
});
