(() => {
  'use strict';

  const modal = document.getElementById('paymentPreviewModal');
  const modalTitle = document.getElementById('paymentPreviewTitle');
  const modalBody = document.getElementById('paymentPreviewBody');
  const modalClose = document.getElementById('paymentPreviewClose');

  const openModal = (title) => {
    modalTitle.textContent = title;
    modal.hidden = false;
    document.body.classList.add('payment-modal-open');
    modalClose.focus();
  };

  const closeModal = () => {
    modal.hidden = true;
    modalBody.innerHTML = '';
    document.body.classList.remove('payment-modal-open');
  };

  modalClose.addEventListener('click', closeModal);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !modal.hidden) {
      closeModal();
    }
  });

  // Automatyczny zapis pól płatności.
  async function savePaymentRow(row) {
    const payload = {
      transfer: Boolean(row.querySelector('.payment-transfer')?.checked),
      due_date: row.querySelector('.payment-due-date')?.value || '',
      settled: Boolean(row.querySelector('.payment-settled')?.checked),
    };

    row.classList.add('is-saving');

    try {
      const response = await fetch(`/payments/${row.dataset.jobId}/update`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.error || `HTTP ${response.status}`);
      }

      row.classList.toggle('is-settled', payload.settled);
    } catch (error) {
      console.error(error);
      alert('❌ Nie udało się zapisać danych płatności.');
    } finally {
      row.classList.remove('is-saving');
    }
  }

  document.addEventListener('change', (event) => {
    const control = event.target.closest(
      '.payment-transfer, .payment-due-date, .payment-settled'
    );
    if (!control) {
      return;
    }

    const row = control.closest('[data-payment-row]');
    if (row) {
      savePaymentRow(row);
    }
  });

  async function openServicePreview(jobId) {
    openModal('Podgląd serwisu');
    modalBody.innerHTML = '<div class="payment-preview-loading">Ładowanie serwisu…</div>';

    try {
      const response = await fetch(`/service_jobs/${jobId}/preview`);
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      modalBody.innerHTML = await response.text();

      // Historia klienta.
      (() => {
        const box = modalBody.querySelector('#clientHistory');
        if (!box) {
          return;
        }

        const clientId = box.dataset.clientId;
        const tbody = box.querySelector('#clientHistoryBody');
        const esc = (value) =>
          (value ?? '').replace(
            /[&<>"']/g,
            (char) =>
              ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#39;',
              })[char]
          );
        const fmt = (value) =>
          new Intl.NumberFormat('pl-PL', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          }).format(Number(value || 0));

        fetch(`/client/${clientId}/history_json`)
          .then((result) => result.json())
          .then(({ items }) => {
            tbody.innerHTML = '';
            if (!items?.length) {
              tbody.innerHTML =
                '<tr><td colspan="6" class="text-center text-muted">Brak historii.</td></tr>';
              return;
            }

            items.forEach((item, index) => {
              const tr = document.createElement('tr');
              tr.innerHTML = `
                <td>${index + 1}</td>
                <td>${esc(item.date || '')}</td>
                <td>${esc(item.name || '')}</td>
                <td>${item.visit ? 'tak' : 'nie'}</td>
                <td class="text-end">${fmt(item.cost)} PLN</td>
                <td>${esc(item.notes || '')}</td>`;
              tbody.appendChild(tr);
            });
          })
          .catch(() => {
            tbody.innerHTML =
              '<tr><td colspan="6" class="text-center text-danger">Błąd ładowania historii.</td></tr>';
          });
      })();

      // Umożliwia edycję pozycji serwisowych i przelicza koszt.
      const recalcSchemaTotal = () => {
        const inputs = [...modalBody.querySelectorAll('#schemaBody .schema-child-price')];
        const total = inputs.reduce((sum, input) => {
          const value = (input.value ?? input.textContent ?? '0').toString().replace(',', '.');
          return sum + (parseFloat(value) || 0);
        }, 0);
        const cost = modalBody.querySelector('#job-cost-display');
        if (cost) {
          cost.textContent = `${total.toFixed(2)} PLN`;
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

        const group = tr.querySelector('.input-group');
        if (group && !group.querySelector('.schema-remove')) {
          const button = document.createElement('button');
          button.type = 'button';
          button.className = 'btn btn-outline-danger btn-sm schema-remove';
          button.textContent = 'Usuń';
          group.appendChild(button);
        }
      };

      const schemaBody = modalBody.querySelector('#schemaBody');
      schemaBody?.querySelectorAll('tr.schema-child-row').forEach(upgradeSchemaRow);

      modalBody.addEventListener('click', (event) => {
        if (event.target.closest('.schema-remove')) {
          event.target.closest('tr')?.remove();
          recalcSchemaTotal();
        }
      });

      recalcSchemaTotal();

      // Obsługa sekcji kolejnego serwisu.
      const completed = modalBody.querySelector('#job-completed');
      const nextSection = modalBody.querySelector('#nextServiceSection');
      const scheduleNext = modalBody.querySelector('#schedule-next-service');
      const typeSelect = modalBody.querySelector('#next-service-type');
      const intervalSelect = modalBody.querySelector('#next-service-interval');
      const nextDate = modalBody.querySelector('#next-service-date');

      if (completed && nextSection) {
        const toggle = () => {
          nextSection.style.display = completed.checked ? 'block' : 'none';
        };
        completed.addEventListener('change', toggle);
        toggle();
      }

      if (scheduleNext) {
        const options = modalBody.querySelector('#next-schedule-options');
        const toggle = () => {
          if (options) {
            options.style.display = scheduleNext.checked ? 'block' : 'none';
          }
        };
        scheduleNext.addEventListener('change', toggle);
        toggle();
      }

      if (typeSelect && intervalSelect && nextDate) {
        const updateDate = () => {
          const baseString = modalBody.querySelector('#job-date')?.value;
          const baseDate = baseString ? new Date(baseString) : new Date();
          const resultDate = new Date(baseDate);
          resultDate.setMonth(
            resultDate.getMonth() + parseInt(intervalSelect.value || '0', 10)
          );
          nextDate.value = resultDate.toISOString().slice(0, 10);
        };

        typeSelect.addEventListener('change', () => {
          const interval =
            parseInt(
              typeSelect.selectedOptions[0]?.getAttribute('data-interval') || '0',
              10
            ) || 0;
          intervalSelect.value = interval;
          updateDate();
        });

        intervalSelect.addEventListener('change', updateDate);
        typeSelect.dispatchEvent(new Event('change'));
      }

      // Zapis całego serwisu.
      const saveButton = modalBody.querySelector('#save-btn');
      saveButton?.addEventListener('click', async () => {
        const serviceLines = [...modalBody.querySelectorAll('#schemaBody tr.schema-child-row')]
          .map((row) => ({
            name: (
              row.querySelector('.schema-child-name')?.value ||
              row.querySelector('.schema-child-name')?.textContent ||
              ''
            ).trim(),
            price:
              parseFloat(
                (
                  row.querySelector('.schema-child-price')?.value ||
                  row.querySelector('.schema-child-price')?.textContent ||
                  '0'
                )
                  .toString()
                  .replace(',', '.')
              ) || 0,
          }))
          .filter((line) => line.name.length > 0);

        const shouldSchedule = scheduleNext?.checked || false;
        const payload = {
          notes: modalBody.querySelector('#job-notes')?.value || '',
          scheduled_date: modalBody.querySelector('#job-date')?.value || '',
          start_time: modalBody.querySelector('#job-start')?.value || '',
          end_time: modalBody.querySelector('#job-end')?.value || '',
          visit_scheduled: modalBody.querySelector('#job-visit')?.checked || false,
          service_completed: completed?.checked || false,
          service_lines: serviceLines,
          schedule_next_service: shouldSchedule,
        };

        if (shouldSchedule) {
          payload.next_service_type = typeSelect?.value;
          payload.next_service_interval = parseInt(intervalSelect?.value || '0', 10) || 0;
          payload.next_service_date = nextDate?.value || '';
          payload.next_service_notes =
            modalBody.querySelector('#next-service-notes')?.value || '';
        }

        const setSelect = modalBody.querySelector('#job-set');
        payload.set_id = setSelect?.value ? parseInt(setSelect.value, 10) : null;

        const response = await fetch(`/service_jobs/${jobId}/update`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });

        if (response.ok) {
          alert('✅ Zapisane');
          location.reload();
        } else {
          alert('❌ Błąd zapisu');
        }
      });
    } catch (error) {
      console.error(error);
      modalBody.innerHTML =
        '<div class="payment-preview-error">Błąd ładowania podglądu serwisu.</div>';
    }
  }

  async function openKpPreview(jobId) {
    openModal('Edycja dokumentu KP');
    modalBody.innerHTML = '<div class="payment-preview-loading">Ładowanie dokumentu KP…</div>';

    try {
      const response = await fetch(`/service_jobs/${jobId}/kp_modal`);
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      modalBody.innerHTML = await response.text();

      const root = modalBody.querySelector('#kp-root');
      const tbody = modalBody.querySelector('#kpBody');
      const total = modalBody.querySelector('#kp-total');
      const addButton = modalBody.querySelector('#kp-add');
      const saveButton = modalBody.querySelector('#kp-save');

      const recalc = () => {
        const sum = [...tbody.querySelectorAll('input[name="kp_price"]')].reduce(
          (value, input) => {
            return (
              value + (parseFloat((input.value || '0').toString().replace(',', '.')) || 0)
            );
          },
          0
        );
        total.textContent = sum.toFixed(2);
      };

      const escapeAttribute = (value) =>
        String(value)
          .replaceAll('&', '&amp;')
          .replaceAll('"', '&quot;')
          .replaceAll('<', '&lt;')
          .replaceAll('>', '&gt;');

      const addRow = (name = '', price = '0.00') => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td>
            <input class="form-control" name="kp_name" value="${escapeAttribute(name)}">
          </td>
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

      recalc();

      tbody.addEventListener('input', (event) => {
        if (event.target.name === 'kp_price') {
          recalc();
        }
      });

      tbody.addEventListener('click', (event) => {
        if (event.target.closest('[data-action="kp-remove"]')) {
          event.target.closest('tr')?.remove();
          recalc();
        }
      });

      addButton?.addEventListener('click', () => addRow());

      saveButton?.addEventListener('click', async () => {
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
          .filter((line) => line.name.length > 0);

        const saveResponse = await fetch(`/service_jobs/${root.dataset.jobId}/update`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ service_lines: lines }),
        });

        if (saveResponse.ok) {
          alert('✅ Zapisane');
          location.reload();
        } else {
          alert('❌ Błąd zapisu');
        }
      });
    } catch (error) {
      console.error(error);
      modalBody.innerHTML =
        '<div class="payment-preview-error">Błąd ładowania dokumentu KP.</div>';
    }
  }

  document.addEventListener('click', (event) => {
    const kpButton = event.target.closest('[data-open-kp]');
    if (kpButton) {
      openKpPreview(kpButton.dataset.jobId);
      return;
    }

    const serviceButton = event.target.closest('[data-open-service]');
    if (serviceButton) {
      openServicePreview(serviceButton.dataset.jobId);
    }
  });

  // Prosta paginacja po stronie przeglądarki, wyglądem zbliżona do starego widoku.
  const tableRows = [
    ...document.querySelectorAll('#paymentsTable tbody tr[data-payment-row]'),
  ];
  const pager = document.getElementById('paymentsPager');
  const pageSize = 25;
  const pages = Math.max(1, Math.ceil(tableRows.length / pageSize));
  let currentPage = 1;

  const showPage = (page) => {
    currentPage = Math.min(Math.max(1, page), pages);

    tableRows.forEach((row, index) => {
      const first = (currentPage - 1) * pageSize;
      row.hidden = index < first || index >= first + pageSize;
    });

    renderPager();
  };

  const renderPager = () => {
    pager.innerHTML = '';
    if (!tableRows.length) {
      return;
    }

    const addButton = (label, page, active = false) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `payments-page-button${active ? ' active' : ''}`;
      button.textContent = label;
      button.addEventListener('click', () => showPage(page));
      pager.appendChild(button);
    };

    const maxVisible = 10;
    let firstPage = Math.max(1, currentPage - 4);
    let lastPage = Math.min(pages, firstPage + maxVisible - 1);
    firstPage = Math.max(1, lastPage - maxVisible + 1);

    if (currentPage > 1) {
      addButton('‹', currentPage - 1);
    }

    for (let page = firstPage; page <= lastPage; page += 1) {
      addButton(String(page), page, page === currentPage);
    }

    if (currentPage < pages) {
      addButton('›', currentPage + 1);
    }
  };

  showPage(1);
})();
