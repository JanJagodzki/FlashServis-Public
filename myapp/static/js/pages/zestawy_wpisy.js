document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.preview-service-job');
  if (!btn) {
    return;
  }

  const jobId = btn.dataset.jobId;
  const modalBody = document.querySelector('#serviceJobModal .modal-body');
  modalBody.innerHTML = '<div class="p-4 text-center">Ładowanie...</div>';

  try {
    const res = await fetch(`/service_jobs/${jobId}/preview`);
    if (!res.ok) {
      throw new Error('load');
    }
    const html = await res.text();
    modalBody.innerHTML = html;
    {
      const box = modalBody.querySelector('#clientHistory');
      if (!box) {
        console.warn('Brak #clientHistory w podglądzie');
      }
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

      tbody.innerHTML =
        '<tr><td colspan="6" class="text-muted text-center">Ładowanie…</td></tr>';

      (async () => {
        const urls = [`/client/${cid}/history_json`, `/client/client/${cid}/history_json`];
        let data = null,
          lastStatus = 0,
          lastUrl = '';
        for (const url of urls) {
          try {
            lastUrl = url;
            const r = await fetch(url);
            lastStatus = r.status;
            if (r.ok) {
              data = await r.json();
              break;
            }
          } catch (e) {
            /* leć dalej */
          }
        }
        console.log('Historia fetch:', { cid, ok: !!data, lastStatus, lastUrl });

        if (!data) {
          tbody.innerHTML =
            '<tr><td colspan="6" class="text-center text-danger">Błąd ładowania historii.</td></tr>';
          return;
        }
        const { items } = data;
        tbody.innerHTML = '';
        if (!items || !items.length) {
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
        <td class="text-end">${fmt(it.cost)}</td>
        <td>${esc(it.notes || '')}</td>
      `;
          tbody.appendChild(tr);
        });
      })();
    }

    // „Kolejny serwis”
    (function initNext() {
      const completedChk = modalBody.querySelector('#job-completed');
      const nextSection = modalBody.querySelector('#nextServiceSection');
      const schedChk = modalBody.querySelector('#schedule-next-service');
      const typeSelect = modalBody.querySelector('#next-service-type');
      const intervalSelect = modalBody.querySelector('#next-service-interval');
      const dateInput = modalBody.querySelector('#next-service-date');

      const toggleNext = () => {
        if (nextSection) {
          nextSection.style.display = completedChk?.checked ? 'block' : 'none';
        }
      };
      completedChk?.addEventListener('change', toggleNext);
      toggleNext();

      if (schedChk) {
        const opts = modalBody.querySelector('#next-schedule-options');
        const toggleOpts = () => {
          if (opts) {
            opts.style.display = schedChk.checked ? 'block' : 'none';
          }
        };
        schedChk.addEventListener('change', toggleOpts);
        toggleOpts();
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
          const opt = typeSelect.selectedOptions[0];
          const iv = parseInt(opt?.getAttribute('data-interval') || '0', 10) || 0;
          intervalSelect.value = iv;
          updateDate();
        });
        intervalSelect.addEventListener('change', updateDate);
        typeSelect.dispatchEvent(new Event('change'));
      }
    })();

    // zapis
    const saveBtn = modalBody.querySelector('#save-btn');
    if (saveBtn) {
      saveBtn.addEventListener('click', async () => {
        const notes = modalBody.querySelector('#job-notes')?.value || '';
        const date = modalBody.querySelector('#job-date')?.value || '';
        const start = modalBody.querySelector('#job-start')?.value || '';
        const end = modalBody.querySelector('#job-end')?.value || '';
        const visit = modalBody.querySelector('#job-visit')?.checked || false;
        const completed = modalBody.querySelector('#job-completed')?.checked || false;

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

        const sched = modalBody.querySelector('#schedule-next-service')?.checked || false;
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
          payload.next_service_type = modalBody.querySelector('#next-service-type')?.value;
          payload.next_service_interval =
            parseInt(modalBody.querySelector('#next-service-interval')?.value || '0', 10) || 0;
          payload.next_service_date =
            modalBody.querySelector('#next-service-date')?.value || '';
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

    new bootstrap.Modal(document.getElementById('serviceJobModal')).show();
  } catch (err) {
    modalBody.innerHTML =
      '<div class="p-4 text-danger text-center">Błąd ładowania danych.</div>';
  }
});
