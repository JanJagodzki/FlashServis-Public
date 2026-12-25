// Mirror the server rule immediately in every service preview, including modals.
document.addEventListener('change', function (event) {
  const input = event.target;
  if (input.id !== 'job-completed' && input.id !== 'job-visit') {
    return;
  }
  const box = input.closest('.modal-body') || input.closest('form') || document;
  const done = box.querySelector('#job-completed');
  const visit = box.querySelector('#job-visit');
  if (done && visit && done.checked) {
    visit.checked = true;
  }
});
