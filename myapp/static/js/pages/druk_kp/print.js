// base.html używa Bootstrap 4.5.2, dlatego modal otwieramy przez jQuery.
// Fallback pozwala wyświetlić okno również wtedy, gdy skrypt Bootstrapa nie zdążył się załadować.
function showAppModal(modalEl) {
  if (!modalEl) {
    return;
  }

  if (window.jQuery && window.jQuery.fn && typeof window.jQuery.fn.modal === 'function') {
    window.jQuery(modalEl).modal({ backdrop: 'static', keyboard: true, show: true });
    return;
  }

  modalEl.style.display = 'block';
  modalEl.classList.add('show');
  modalEl.removeAttribute('aria-hidden');
  modalEl.setAttribute('aria-modal', 'true');
  document.body.classList.add('modal-open');
}

function hideAppModal(modalEl) {
  if (!modalEl) {
    return;
  }

  if (window.jQuery && window.jQuery.fn && typeof window.jQuery.fn.modal === 'function') {
    window.jQuery(modalEl).modal('hide');
    return;
  }

  modalEl.classList.remove('show');
  modalEl.style.display = 'none';
  modalEl.setAttribute('aria-hidden', 'true');
  modalEl.removeAttribute('aria-modal');
  document.body.classList.remove('modal-open');
}
// proste akcje nagłówka
document.getElementById('btn-print-list')?.addEventListener('click', () => window.print());
document
  .getElementById('btn-generate-kp')
  ?.addEventListener('click', () => alert('Generator KP, do podłączenia.'));
document
  .getElementById('btn-print-kp')
  ?.addEventListener('click', () => alert('Druk KP, do podłączenia.'));

(() => {
  const recipient = document.getElementById('sms-recipient');
  const message = document.getElementById('sms-message');
  const counter = document.getElementById('sms-char-count');
  const sendButton = document.getElementById('btn-send-sms');

  const refreshCounter = () => {
    if (counter && message) {
      counter.textContent = String(message.value.length);
    }
  };

  message?.addEventListener('input', refreshCounter);
  refreshCounter();

  sendButton?.addEventListener('click', () => {
    const content = (message?.value || '').trim();

    if (!content) {
      alert('Wpisz treść wiadomości SMS.');
      message?.focus();
      return;
    }

    const selectedOption = recipient?.selectedOptions?.[0];
    const recipientLabel = selectedOption?.textContent?.trim() || 'wybranego odbiorcy';

    alert(
      `Panel SMS jest gotowy wizualnie.\n\n` +
        `Odbiorca: ${recipientLabel}\n` +
        `Treść: ${content}\n\n` +
        `Wysyłanie zostanie uruchomione po podłączeniu API SMS.`
    );
  });
})();

// WYBÓR WIZYT DO ZBIORCZEGO WYDRUKU KP
(() => {
  const selectAll = document.getElementById('kp-select-all');
  const selectedButton = document.getElementById('btn-print-selected-kp');
  const selectedCount = document.getElementById('selected-kp-count');

  const getCheckboxes = () => Array.from(document.querySelectorAll('.kp-job-select'));

  const getSelectedIds = () =>
    getCheckboxes()
      .filter((checkbox) => checkbox.checked)
      .map((checkbox) => checkbox.value);

  const refreshSelection = () => {
    const checkboxes = getCheckboxes();
    const selectedIds = getSelectedIds();
    const count = selectedIds.length;

    if (selectedCount) {
      selectedCount.textContent = `(${count})`;
    }

    if (selectedButton) {
      selectedButton.disabled = count === 0;
    }

    checkboxes.forEach((checkbox) => {
      checkbox.closest('tr')?.classList.toggle('kp-selected-row', checkbox.checked);
    });

    if (selectAll) {
      selectAll.checked = checkboxes.length > 0 && count === checkboxes.length;

      selectAll.indeterminate = count > 0 && count < checkboxes.length;
    }
  };

  selectAll?.addEventListener('change', () => {
    getCheckboxes().forEach((checkbox) => {
      checkbox.checked = selectAll.checked;
    });

    refreshSelection();
  });

  document.addEventListener('change', (event) => {
    if (!event.target.matches('.kp-job-select')) {
      return;
    }

    refreshSelection();
  });

  selectedButton?.addEventListener('click', () => {
    const selectedIds = getSelectedIds();

    if (!selectedIds.length) {
      alert('Zaznacz co najmniej jedną wizytę.');
      return;
    }

    const baseUrl = selectedButton.dataset.baseUrl;
    const url = new URL(baseUrl, window.location.origin);

    // Każde ID przekazujemy osobno. Backend dodatkowo wymaga trybu selected_only.
    url.searchParams.set('selected_only', '1');
    selectedIds.forEach((id) => url.searchParams.append('job_ids', id));
    window.open(url.toString(), '_blank', 'noopener');
  });

  refreshSelection();
})();
