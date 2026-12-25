/* FlashServis: formularze wizyty na telefonie, bez zależności zewnętrznych. */
(() => {
  'use strict';
  document.querySelectorAll('.js-only').forEach((element) => {
    element.hidden = false;
  });
  const error = document.getElementById('form-error');
  if (error) {
    error.focus({ preventScroll: false });
  }
  const plan = document.getElementById('plan-form');
  if (plan) {
    const dateInput = document.getElementById('next-date');
    const intervalButtons = [...plan.querySelectorAll('[data-months]')];
    const suggest = (months) => {
      months = Number(months);
      if (!Number.isInteger(months) || months < 1 || months > 36) {
        months = 6;
      }
      const [year, month, day] = plan.dataset.baseDate.split('-').map(Number);
      const end = new Date(Date.UTC(year, month - 1 + months + 1, 0));
      const result = new Date(
        Date.UTC(year, month - 1 + months, Math.min(day, end.getUTCDate()))
      );
      dateInput.value =
        result.getUTCFullYear() > 9999
          ? '9999-12-31'
          : `${result.getUTCFullYear()}-${String(result.getUTCMonth() + 1).padStart(2, '0')}-${String(result.getUTCDate()).padStart(2, '0')}`;
      intervalButtons.forEach((button) => {
        const active = Number(button.dataset.months) === months;
        button.classList.toggle('active', active);
        button.setAttribute('aria-pressed', String(active));
      });
    };
    intervalButtons.forEach((button) =>
      button.addEventListener('click', () => suggest(button.dataset.months))
    );
    document
      .getElementById('service-type')
      .addEventListener('change', (event) =>
        suggest(event.target.selectedOptions[0].dataset.interval)
      );
    dateInput.addEventListener('change', () =>
      intervalButtons.forEach((button) => {
        button.classList.remove('active');
        button.setAttribute('aria-pressed', 'false');
      })
    );
  }
  document.querySelectorAll('.save-form').forEach((form) =>
    form.addEventListener('submit', (event) => {
      if (form.dataset.saving === 'true') {
        event.preventDefault();
        return;
      }
      if (!form.checkValidity()) {
        return;
      }
      form.dataset.saving = 'true';
      const submit = form.querySelector('[type=submit]');
      submit.disabled = true;
      submit.textContent = 'Zapisywanie…';
    })
  );
  // Strona z pamięci historii musi ponownie pozwalać na zapis.
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) {
      window.location.reload();
    }
  });
  const form = document.getElementById('photo-form');
  if (!form || !window.fetch || !window.FormData) {
    return;
  }
  const input = document.getElementById('photo-input');
  const submit = document.getElementById('photo-submit');
  const status = document.getElementById('photo-status');
  const preview = document.getElementById('photo-preview');
  let previewUrl = null;
  input.hidden = true;
  document.getElementById('photo-input-label').hidden = true;
  submit.hidden = true;
  const message = (text, isError = false) => {
    status.textContent = text;
    status.classList.toggle('error-text', isError);
  };
  form.querySelectorAll('[data-photo-source]').forEach((button) =>
    button.addEventListener('click', () => {
      if (button.dataset.photoSource === 'camera') {
        input.setAttribute('capture', 'environment');
      } else {
        input.removeAttribute('capture');
      }
      input.click();
    })
  );
  input.addEventListener('change', () => {
    const file = input.files[0];
    if (!file) {
      return;
    }
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
    document.getElementById('selected-photo').hidden = false;
    document.getElementById('photo-filename').textContent = file.name;
    submit.hidden = false;
    message('Zdjęcie gotowe do zapisania.');
  });
  async function compress(file) {
    const image = new Image();
    const source = URL.createObjectURL(file);
    try {
      await new Promise((resolve, reject) => {
        image.onload = resolve;
        image.onerror = reject;
        image.src = source;
      });
      const canvas = document.createElement('canvas');
      let maximum = 1600;
      for (let round = 0; round < 4; round++) {
        const scale = Math.min(1, maximum / Math.max(image.naturalWidth, image.naturalHeight));
        canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
        const context = canvas.getContext('2d');
        context.fillStyle = '#fff';
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        for (const quality of [0.85, 0.7, 0.55]) {
          const blob = await new Promise((resolve) =>
            canvas.toBlob(resolve, 'image/jpeg', quality)
          );
          if (blob && blob.size < 700 * 1024) {
            return blob;
          }
        }
        maximum = Math.round(maximum * 0.7);
      }
      throw new Error('Zdjęcie jest zbyt duże. Spróbuj wybrać mniejszy plik.');
    } catch (error) {
      if (error instanceof Error && error.message) {
        throw error;
      }
      throw new Error('Nie można odczytać zdjęcia. Wybierz JPG, PNG lub WEBP.');
    } finally {
      URL.revokeObjectURL(source);
    }
  }
  let saving = false;
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (saving) {
      return;
    }
    const file = input.files[0];
    if (!file) {
      message('Najpierw wybierz zdjęcie.', true);
      return;
    }
    saving = true;
    submit.disabled = true;
    const sourceButtons = [...form.querySelectorAll('[data-photo-source]')];
    sourceButtons.forEach((button) => (button.disabled = true));
    try {
      message('Przygotowywanie zdjęcia…');
      const blob = await compress(file);
      const data = new FormData(form);
      data.set('photo', blob, 'zdjecie.jpg');
      message('Zapisywanie zdjęcia…');
      const response = await fetch(form.action, {
        method: 'POST',
        body: data,
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin',
      });
      if (response.redirected) {
        window.location.assign(response.url);
        return;
      }
      let result;
      try {
        result = await response.json();
      } catch (_) {
        throw new Error(
          response.status === 413
            ? 'Zdjęcie jest za duże. Wybierz mniejszy plik.'
            : 'Nie udało się zapisać zdjęcia. Spróbuj ponownie.'
        );
      }
      if (!response.ok || !result.success) {
        throw new Error(result.message || 'Nie udało się zapisać zdjęcia.');
      }
      window.location.assign(result.redirect);
    } catch (error) {
      message(error.message || 'Brak połączenia. Spróbuj ponownie.', true);
    } finally {
      saving = false;
      submit.disabled = false;
      sourceButtons.forEach((button) => (button.disabled = false));
    }
  });
})();
