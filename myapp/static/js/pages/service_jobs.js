function fsShowServiceJobModal() {
  const modal = document.getElementById('serviceJobModal');
  if (!modal) {
    throw new Error('Brak okna podglądu serwisu.');
  }
  if (window.bootstrap && typeof window.bootstrap.Modal === 'function') {
    const Modal = window.bootstrap.Modal;
    const instance =
      typeof Modal.getOrCreateInstance === 'function'
        ? Modal.getOrCreateInstance(modal)
        : (typeof Modal.getInstance === 'function' && Modal.getInstance(modal)) ||
          new Modal(modal);
    instance.show();
  } else if (window.jQuery && typeof window.jQuery.fn.modal === 'function') {
    window.jQuery(modal).modal('show');
  } else {
    throw new Error('Nie załadowano obsługi okien Bootstrap. Odśwież stronę.');
  }
}
document.addEventListener('click', function (event) {
  const closeButton = event.target.closest('#serviceJobModal [data-bs-dismiss="modal"]');
  if (
    closeButton &&
    window.jQuery &&
    typeof window.jQuery.fn.modal === 'function' &&
    !(window.bootstrap && typeof window.bootstrap.Modal === 'function')
  ) {
    window.jQuery(document.getElementById('serviceJobModal')).modal('hide');
  }
});
