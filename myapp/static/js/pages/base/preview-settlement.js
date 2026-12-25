// PODGLĄD SERWISU: CZERWONY X + „SERWIS ROZLICZONY”

function closeServicePreviewModal(modal) {
  if (!(modal instanceof Element)) {
    return;
  }

  /* Najpierw prosimy framework o zamknięcie, jeśli jest dostępny. */
  try {
    if (window.bootstrap?.Modal) {
      const instance = window.bootstrap.Modal.getInstance?.(modal);
      instance?.hide?.();
    }
  } catch (error) {
    console.warn('Bootstrap 5: błąd zamykania modala.', error);
  }

  try {
    if (window.jQuery?.fn?.modal) {
      window.jQuery(modal).modal('hide');
    }
  } catch (error) {
    console.warn('Bootstrap 4: błąd zamykania modala.', error);
  }

  /* I niezależnie od Bootstrapa zawsze domykamy modal ręcznie. */
  modal.classList.remove('show');
  modal.style.setProperty('display', 'none', 'important');
  modal.setAttribute('aria-hidden', 'true');
  modal.removeAttribute('aria-modal');
  modal.removeAttribute('role');

  document.body.classList.remove('modal-open');
  document.body.style.removeProperty('padding-right');
  document.body.style.removeProperty('overflow');

  document.querySelectorAll('.modal-backdrop').forEach((backdrop) => backdrop.remove());
}

/*
  Delegowana obsługa w fazie capture. Dzięki temu X działa również wtedy,
  gdy Service Jobs tworzy/ładuje modal dynamicznie albo Bootstrap przechwytuje click.
*/
document.addEventListener(
  'click',
  (event) => {
    const closeButton = event.target.closest(
      '#serviceJobModal .service-preview-global-close, #serviceJobModal .btn-close, #serviceJobModal [data-bs-dismiss="modal"], #serviceJobModal [data-dismiss="modal"]'
    );
    if (!closeButton) {
      return;
    }

    const modal = closeButton.closest('#serviceJobModal');
    if (!modal) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    event.stopImmediatePropagation();
    closeServicePreviewModal(modal);
  },
  true
);

function ensureServicePreviewCloseButton(root) {
  if (!(root instanceof Element || root instanceof Document)) {
    return;
  }

  const modals = [];
  if (root instanceof Element && root.matches('#serviceJobModal')) {
    modals.push(root);
  }
  root.querySelectorAll?.('#serviceJobModal').forEach((modal) => modals.push(modal));

  modals.forEach((modal) => {
    let closeButton = modal.querySelector(
      '.service-preview-global-close, .btn-close, [data-bs-dismiss="modal"], [data-dismiss="modal"]'
    );

    if (!closeButton) {
      closeButton = document.createElement('button');
      closeButton.type = 'button';
      closeButton.className = 'service-preview-global-close';
      closeButton.setAttribute('aria-label', 'Zamknij podgląd serwisu');
      closeButton.title = 'Zamknij';
      modal.appendChild(closeButton);
    }

    if (closeButton.dataset.serviceCloseBound !== '1') {
      closeButton.dataset.serviceCloseBound = '1';
      closeButton.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        closeServicePreviewModal(modal);
      });
    }
  });
}

function servicePreviewJobId(root) {
  const saveButton = root.querySelector?.('#save-btn[data-job-id]');
  const raw = saveButton?.dataset?.jobId || '';
  const jobId = Number.parseInt(raw, 10);
  return Number.isFinite(jobId) && jobId > 0 ? jobId : null;
}

function setSettledStatus(statusElement, message = '', kind = '') {
  if (!statusElement) {
    return;
  }
  statusElement.textContent = message;
  statusElement.classList.remove('is-success', 'is-error', 'is-saving');
  if (kind) {
    statusElement.classList.add(kind);
  }
}

async function refreshServiceSettledState(container) {
  const completed = container.querySelector('#job-completed');
  const settled = container.querySelector('#job-settled');
  const wrap = container.querySelector('.service-settled-wrap');
  const status = container.querySelector('.service-settled-status');
  const jobId = servicePreviewJobId(container);

  if (!completed || !settled || !wrap || !jobId) {
    return;
  }

  /* Checkbox rozliczenia ma sens tylko dla serwisu oznaczonego jako zakończony. */
  wrap.style.display = completed.checked ? '' : 'none';
  if (!completed.checked) {
    settled.checked = false;
    settled.disabled = true;
    setSettledStatus(status, '');
    return;
  }

  settled.disabled = true;
  setSettledStatus(status, '');

  try {
    const response = await fetch(`/payments/${jobId}/settled`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    });
    const data = await response.json().catch(() => ({}));

    if (!response.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }

    if (!data.completed) {
      settled.checked = false;
      settled.disabled = true;
      setSettledStatus(status, '');
      return;
    }

    settled.checked = Boolean(data.settled);
    settled.disabled = false;
    setSettledStatus(status, '');
  } catch (error) {
    settled.disabled = true;
    setSettledStatus(status, `Nie udało się odczytać płatności: ${error.message}`, 'is-error');
  }
}

function ensureServiceSettledCheckbox(root) {
  if (!(root instanceof Element || root instanceof Document)) {
    return;
  }

  const containers = [];

  const addContainer = (candidate) => {
    if (!(candidate instanceof Element)) {
      return;
    }
    if (!candidate.querySelector('#job-completed')) {
      return;
    }
    if (!candidate.querySelector('#save-btn[data-job-id]')) {
      return;
    }
    if (!containers.includes(candidate)) {
      containers.push(candidate);
    }
  };

  if (root instanceof Element) {
    if (root.matches('#serviceJobModal .modal-body, #job-modal .job-modal-body')) {
      addContainer(root);
    }
    const directCompleted = root.matches('#job-completed')
      ? root
      : root.querySelector('#job-completed');
    if (directCompleted) {
      addContainer(
        directCompleted.closest(
          '.modal-body, .job-modal-body, #serviceJobModal, #job-modal'
        ) || directCompleted.parentElement
      );
    }
  }

  root
    .querySelectorAll?.('#serviceJobModal .modal-body, #job-modal .job-modal-body')
    .forEach(addContainer);

  containers.forEach((container) => {
    const completed = container.querySelector('#job-completed');
    if (!completed) {
      return;
    }

    let wrap = container.querySelector('.service-settled-wrap');

    if (!wrap) {
      wrap = document.createElement('div');
      wrap.className = 'form-check service-settled-wrap';
      wrap.innerHTML = `
        <input class="form-check-input" type="checkbox" id="job-settled" disabled>
        <label class="form-check-label" for="job-settled">Serwis rozliczony</label>
        <span class="service-settled-status"></span>
      `;

      const completedRow = completed.closest('.form-check') || completed.parentElement;
      if (completedRow?.parentNode) {
        completedRow.insertAdjacentElement('afterend', wrap);
      } else {
        completed.insertAdjacentElement('afterend', wrap);
      }
    }

    if (container.dataset.serviceSettledReady !== '1') {
      container.dataset.serviceSettledReady = '1';

      completed.addEventListener('change', () => {
        refreshServiceSettledState(container);
      });

      const settled = wrap.querySelector('#job-settled');
      settled?.addEventListener('change', async () => {
        const jobId = servicePreviewJobId(container);
        const status = wrap.querySelector('.service-settled-status');
        if (!jobId) {
          return;
        }

        const requestedValue = Boolean(settled.checked);
        settled.disabled = true;
        setSettledStatus(status, '');

        try {
          const response = await fetch(`/payments/${jobId}/settled`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Accept: 'application/json',
            },
            body: JSON.stringify({ settled: requestedValue }),
          });
          const data = await response.json().catch(() => ({}));

          if (!response.ok || data.ok === false) {
            throw new Error(data.error || `HTTP ${response.status}`);
          }

          settled.checked = Boolean(data.settled);
          settled.disabled = false;
          setSettledStatus(status, '');
        } catch (error) {
          settled.checked = !requestedValue;
          settled.disabled = false;
          setSettledStatus(status, `Błąd zapisu: ${error.message}`, 'is-error');
        }
      });
    }

    refreshServiceSettledState(container);
  });
}

function enhanceServicePreview(root = document) {
  ensureServicePreviewCloseButton(root);
  ensureServiceSettledCheckbox(root);
}
