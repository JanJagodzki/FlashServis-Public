// GLOBALNA OBSŁUGA SCHEMATU W DYNAMICZNIE ŁADOWANYCH MODALACH

function parseServicePrice(value) {
  const normalized = String(value ?? '0')
    .replace(/\s/g, '')
    .replace(',', '.');

  const price = parseFloat(normalized);
  return Number.isFinite(price) ? price : 0;
}

function recalculateServicePreviewTotal(modalBody) {
  if (!modalBody) {
    return;
  }

  const prices = modalBody.querySelectorAll('#schemaBody .schema-child-price');

  let total = 0;

  prices.forEach((input) => {
    total += parseServicePrice(input.value);
  });

  const costDisplay = modalBody.querySelector('#job-cost-display');

  if (costDisplay) {
    costDisplay.textContent = `${total.toFixed(2)} PLN`;
  }

  const parentPrice = modalBody.querySelector('.schema-parent-price');

  if (parentPrice) {
    parentPrice.value = total.toFixed(2);
  }
}

// DODAWANIE NOWEJ POZYCJI

document.addEventListener('click', (event) => {
  const addButton = event.target.closest('#schema-add-row');

  if (!addButton) {
    return;
  }

  event.preventDefault();
  event.stopPropagation();

  const modalBody = addButton.closest('.modal-body');

  if (!modalBody) {
    console.error('Nie znaleziono .modal-body');
    return;
  }

  const schemaBody = modalBody.querySelector('#schemaBody');

  if (!schemaBody) {
    console.error('Nie znaleziono #schemaBody');
    return;
  }

  const row = document.createElement('tr');
  row.className = 'schema-child-row';

  row.innerHTML = `
    <td>
      <input
        type="text"
        class="form-control schema-child-name"
        placeholder="Nazwa usługi"
        value="">
    </td>

    <td>
      <div class="input-group">
        <input
          type="number"
          step="0.01"
          min="0"
          inputmode="decimal"
          class="form-control text-end schema-child-price"
          value="0.00">

        <span class="input-group-text">PLN</span>

        <button
          type="button"
          class="btn btn-outline-danger btn-sm schema-remove">
          Usuń
        </button>
      </div>
    </td>
  `;

  schemaBody.appendChild(row);

  const nameInput = row.querySelector('.schema-child-name');

  if (nameInput) {
    nameInput.focus();
  }

  recalculateServicePreviewTotal(modalBody);
});

// USUWANIE POZYCJI

document.addEventListener('click', (event) => {
  const removeButton = event.target.closest('.schema-remove');

  if (!removeButton) {
    return;
  }

  event.preventDefault();

  const modalBody = removeButton.closest('.modal-body');
  const row = removeButton.closest('tr');

  if (row) {
    row.remove();
  }

  recalculateServicePreviewTotal(modalBody);
});

// PRZELICZANIE CENY PODCZAS WPISYWANIA

document.addEventListener('input', (event) => {
  if (!event.target.matches('#schemaBody .schema-child-price')) {
    return;
  }

  const modalBody = event.target.closest('.modal-body');

  recalculateServicePreviewTotal(modalBody);
});

// GLOBALNA SYNCHRONIZACJA: INTERWAŁ KOLEJNEGO SERWISU -> DATA
// + KOLOROWANIE HISTORII

function addMonthsClampedISO(baseISO, monthsToAdd) {
  const match = String(baseISO || '').match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) {
    return '';
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const months = Number.parseInt(monthsToAdd, 10) || 0;

  const zeroBasedTarget = month - 1 + months;
  const targetYear = year + Math.floor(zeroBasedTarget / 12);
  const targetMonthIndex = ((zeroBasedTarget % 12) + 12) % 12;
  const lastDay = new Date(targetYear, targetMonthIndex + 1, 0).getDate();
  const targetDay = Math.min(day, lastDay);

  return `${targetYear}-${String(targetMonthIndex + 1).padStart(2, '0')}-${String(targetDay).padStart(2, '0')}`;
}

function servicePreviewRoot(element) {
  return element?.closest('#serviceJobModal, #job-modal, .modal, .job-modal') || document;
}

function syncNextServiceDate(sourceElement) {
  const root = servicePreviewRoot(sourceElement);
  const intervalSelect = root.querySelector('#next-service-interval');
  const dateInput = root.querySelector('#next-service-date');
  const baseInput = root.querySelector('#job-date');

  if (!intervalSelect || !dateInput) {
    return;
  }

  const baseISO = baseInput?.value || new Date().toISOString().slice(0, 10);
  const result = addMonthsClampedISO(baseISO, intervalSelect.value);
  if (!result) {
    return;
  }

  dateInput.value = result;
  dateInput.setAttribute('value', result);

  /*
    Ważne: globalny duży kalendarz w base.html synchronizuje widok po
    zdarzeniach input/change. Samo ustawienie .value nie wystarczało.
  */
  dateInput.dispatchEvent(new Event('input', { bubbles: true }));
  dateInput.dispatchEvent(new Event('change', { bubbles: true }));
}

function paintHistoryRow(row) {
  if (!(row instanceof HTMLTableRowElement)) {
    return;
  }
  if (row.querySelector('.text-muted, .text-danger') && row.cells.length <= 1) {
    return;
  }

  let scheduled = null;
  const checkbox = row.querySelector('td:nth-child(4) input[type="checkbox"]');

  if (checkbox) {
    scheduled = checkbox.checked;
  } else if (row.cells.length >= 4) {
    const value = (row.cells[3].textContent || '').trim().toLowerCase();
    if (value.includes('tak') || value.includes('✅') || value === '1' || value === 'true') {
      scheduled = true;
    } else if (
      value.includes('nie') ||
      value.includes('●') ||
      value === '0' ||
      value === 'false' ||
      value === ''
    ) {
      scheduled = false;
    }
  }

  row.classList.toggle('history-visit-yes', scheduled === true);
  row.classList.toggle('history-visit-no', scheduled === false);
}

function refreshHistoryColors(root = document) {
  if (!(root instanceof Document || root instanceof Element)) {
    return;
  }
  root
    .querySelectorAll('#historyModal tbody tr, #clientHistory tbody tr')
    .forEach(paintHistoryRow);
}

document.addEventListener('change', (event) => {
  const target = event.target;
  if (!(target instanceof Element)) {
    return;
  }

  if (target.matches('#next-service-type')) {
    const root = servicePreviewRoot(target);
    const intervalSelect = root.querySelector('#next-service-interval');
    const selected = target.selectedOptions?.[0];
    const defaultInterval = Number.parseInt(selected?.dataset?.interval || '', 10);

    if (intervalSelect && Number.isFinite(defaultInterval) && defaultInterval > 0) {
      intervalSelect.value = String(defaultInterval);
    }
    syncNextServiceDate(target);
  }

  if (target.matches('#next-service-interval, #job-date, #schedule-next-service')) {
    syncNextServiceDate(target);
  }

  if (target.matches('#historyModal tbody input[type="checkbox"]')) {
    paintHistoryRow(target.closest('tr'));
  }
});

/* Obsługa także wtedy, gdy select działa przez input (np. niestandardowy UI). */
document.addEventListener('input', (event) => {
  const target = event.target;
  if (!(target instanceof Element)) {
    return;
  }
  if (target.matches('#next-service-interval')) {
    syncNextServiceDate(target);
  }
});

const serviceHistoryObserver = new MutationObserver((mutations) => {
  for (const mutation of mutations) {
    mutation.addedNodes.forEach((node) => {
      if (node.nodeType !== Node.ELEMENT_NODE) {
        return;
      }
      const element = node;
      if (element.matches?.('#historyModal tbody tr, #clientHistory tbody tr')) {
        paintHistoryRow(element);
      }
      refreshHistoryColors(element);
      enhanceServicePreview(element);
    });
  }
});

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => {
    serviceHistoryObserver.observe(document.body, { childList: true, subtree: true });
    refreshHistoryColors();
    enhanceServicePreview();
  });
} else {
  serviceHistoryObserver.observe(document.body, { childList: true, subtree: true });
  refreshHistoryColors();
  enhanceServicePreview();
}
