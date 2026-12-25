// Obsługa przycisków działa również dla wierszy dodanych już po wczytaniu strony.
document.addEventListener('click', (event) => {
  const button = event.target.closest('button, a');
  if (!button) {
    return;
  }
  if (button.dataset.confirmClick && !confirm(button.dataset.confirmClick)) {
    event.preventDefault();
    return;
  }

  const value = button.dataset.argument;
  switch (button.dataset.action) {
    case 'openAddModal':
      openAddModal();
      break;
    case 'openEditModal':
      openEditModal(Number(value));
      break;
    case 'closeModal':
      closeModal();
      break;
    case 'openProductModal':
      openProductModal();
      break;
    case 'closeProductModal':
      closeProductModal();
      break;
    case 'openSchematList':
      openSchematList();
      break;
    case 'closeSchematList':
      closeSchematList();
      break;
    case 'closeHistoryModal':
      closeHistoryModal();
      break;
    case 'insertSchemat':
      insertSchemat(value);
      break;
    case 'useTemplate':
      useTemplate(Number(value));
      break;
    case 'removeRow':
      removeRow(button);
      break;
  }
});

document.addEventListener('submit', (event) => {
  const message = event.target.dataset.confirmSubmit;
  if (message && !confirm(message)) {
    event.preventDefault();
  }
});

document.addEventListener('change', (event) => {
  const field = event.target;
  if (field.dataset.submitFilter) {
    if (field.dataset.submitFilter === 'county') {
      document.getElementById('client-county').value = '';
    }
    field.form.submit();
  }
  switch (field.dataset.action) {
    case 'toggleServiceCols':
      toggleServiceCols(field.checked);
      break;
    case 'onIntervalChange':
      onIntervalChange(field);
      break;
    case 'toggleDateInput':
      toggleDateInput(field);
      break;
  }
});

for (const bar of document.querySelectorAll('[data-bar-height]')) {
  bar.style.height = bar.dataset.barHeight;
}
