(() => {
  'use strict';

  const months = [
    'Styczeń',
    'Luty',
    'Marzec',
    'Kwiecień',
    'Maj',
    'Czerwiec',
    'Lipiec',
    'Sierpień',
    'Wrzesień',
    'Październik',
    'Listopad',
    'Grudzień',
  ];

  const monthsGenitive = [
    'stycznia',
    'lutego',
    'marca',
    'kwietnia',
    'maja',
    'czerwca',
    'lipca',
    'sierpnia',
    'września',
    'października',
    'listopada',
    'grudnia',
  ];

  const weekdaysLong = [
    'niedziela',
    'poniedziałek',
    'wtorek',
    'środa',
    'czwartek',
    'piątek',
    'sobota',
  ];

  const commonCaptions = {
    date_from: 'Data od',
    date_to: 'Data do',
    datefrominput: 'Data od',
    datetoinput: 'Data do',
    last_service: 'Data ostatniego serwisu',
    suggested_date: 'Sugerowana data',
    scheduled_date: 'Termin serwisu',
    'job-date': 'Termin serwisu',
    'next-service-date': 'Następny serwis',
    'kp-date': 'Data wystawienia',
  };

  const entries = new Set();
  let openedEntry = null;

  const parseISO = (value) => {
    if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      return null;
    }
    const [year, month, day] = value.split('-').map(Number);
    const result = new Date(year, month - 1, day);

    if (
      Number.isNaN(result.getTime()) ||
      result.getFullYear() !== year ||
      result.getMonth() !== month - 1 ||
      result.getDate() !== day
    ) {
      return null;
    }

    return result;
  };

  const toISO = (date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

  const sameDay = (a, b) =>
    Boolean(a && b) &&
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate();

  const formatLong = (date) =>
    `${weekdaysLong[date.getDay()]}, ${date.getDate()} ${monthsGenitive[date.getMonth()]} ${date.getFullYear()}`;

  const normalizeKey = (value) =>
    (value || '')
      .toLowerCase()
      .replace(/\[\]/g, '')
      .replace(/[^a-z0-9_-]/g, '');

  const getCaption = (input) => {
    const explicit = input.dataset.dateCaption || input.getAttribute('aria-label');
    if (explicit) {
      return explicit.replace(/:\s*$/, '').trim();
    }

    if (input.id) {
      const label = document.querySelector(`label[for="${CSS.escape(input.id)}"]`);
      const labelText = label?.textContent?.replace(/:\s*$/, '').trim();
      if (labelText) {
        return labelText;
      }
    }

    const nearbyLabel = input
      .closest('.form-group, .form-floating, td, .col, [class*="col-"]')
      ?.querySelector('label');
    const nearbyText = nearbyLabel?.textContent?.replace(/:\s*$/, '').trim();
    if (nearbyText) {
      return nearbyText;
    }

    const keyCandidates = [input.id, input.name].map(normalizeKey);
    for (const key of keyCandidates) {
      if (commonCaptions[key]) {
        return commonCaptions[key];
      }
      const cleanKey = key.replace(/-/g, '_');
      if (commonCaptions[cleanKey]) {
        return commonCaptions[cleanKey];
      }
    }

    return 'Wybierz datę';
  };

  const isBefore = (a, b) => a && b && a.getTime() < b.getTime();
  const isAfter = (a, b) => a && b && a.getTime() > b.getTime();

  const dispatchValueEvents = (input) => {
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
  };

  const createCalendarMarkup = () => {
    const calendar = document.createElement('div');
    calendar.className = 'global-date-calendar';
    calendar.setAttribute('role', 'dialog');
    calendar.setAttribute('aria-modal', 'false');
    calendar.innerHTML = `
      <div class="global-date-calendar-head">
        <div class="global-date-calendar-selects">
          <select class="global-date-calendar-select" data-native-select data-global-month aria-label="Wybierz miesiąc"></select>
          <select class="global-date-calendar-select" data-native-select data-global-year aria-label="Wybierz rok"></select>
        </div>
        <div class="global-date-calendar-nav">
          <button type="button" data-global-prev aria-label="Poprzedni miesiąc">‹</button>
          <button type="button" data-global-next aria-label="Następny miesiąc">›</button>
        </div>
      </div>
      <div class="global-date-calendar-body">
        <div class="global-date-calendar-weekdays">
          <div class="global-date-calendar-weekday">Pon</div>
          <div class="global-date-calendar-weekday">Wt</div>
          <div class="global-date-calendar-weekday">Śr</div>
          <div class="global-date-calendar-weekday">Czw</div>
          <div class="global-date-calendar-weekday">Pt</div>
          <div class="global-date-calendar-weekday">Sob</div>
          <div class="global-date-calendar-weekday">Nie</div>
        </div>
        <div class="global-date-calendar-days" data-global-days></div>
      </div>
      <div class="global-date-calendar-footer">
        <button type="button" class="global-date-calendar-clear" data-global-clear>Wyczyść</button>
        <button type="button" class="global-date-calendar-today" data-global-today>Dzisiaj</button>
      </div>`;
    return calendar;
  };

  const closeCalendar = (entry) => {
    if (!entry) {
      return;
    }
    entry.calendar.classList.remove('open');
    entry.trigger.setAttribute('aria-expanded', 'false');
    if (openedEntry === entry) {
      openedEntry = null;
    }
  };

  const closeAll = (except) => {
    entries.forEach((entry) => {
      if (entry !== except) {
        closeCalendar(entry);
      }
    });
  };

  const positionCalendar = (entry) => {
    if (!entry?.calendar.classList.contains('open')) {
      return;
    }

    const padding = 10;
    const rect = entry.trigger.getBoundingClientRect();
    const width = Math.min(460, Math.max(300, window.innerWidth - padding * 2));
    entry.calendar.style.width = `${width}px`;

    const height = entry.calendar.offsetHeight;
    let left;
    let top;

    if (window.innerWidth <= 576) {
      left = Math.max(padding, (window.innerWidth - width) / 2);
      top = Math.max(padding, (window.innerHeight - height) / 2);
    } else {
      left = Math.min(
        Math.max(padding, rect.left),
        Math.max(padding, window.innerWidth - width - padding)
      );

      const spaceBelow = window.innerHeight - rect.bottom - padding;
      const spaceAbove = rect.top - padding;

      if (spaceBelow >= height || spaceBelow >= spaceAbove) {
        top = Math.min(
          rect.bottom + 9,
          Math.max(padding, window.innerHeight - height - padding)
        );
      } else {
        top = Math.max(padding, rect.top - height - 9);
      }
    }

    entry.calendar.style.left = `${Math.round(left)}px`;
    entry.calendar.style.top = `${Math.round(top)}px`;
  };

  const syncDisabledState = (entry) => {
    entry.trigger.disabled = entry.input.disabled || entry.input.readOnly;
  };

  const updateDisplay = (entry) => {
    entry.selected = parseISO(entry.input.value);

    if (!entry.selected) {
      entry.valueEl.textContent = 'Wybierz datę';
      entry.valueEl.classList.add('empty');
      return;
    }

    entry.valueEl.textContent = formatLong(entry.selected);
    entry.valueEl.classList.remove('empty');
  };

  const rebuildYearOptions = (entry) => {
    const selectedYear = entry.selected?.getFullYear();
    const viewYear = entry.view.getFullYear();
    const minDate = parseISO(entry.input.min);
    const maxDate = parseISO(entry.input.max);

    let firstYear = minDate?.getFullYear() ?? 1900;
    let lastYear = maxDate?.getFullYear() ?? 2100;

    if (selectedYear) {
      firstYear = Math.min(firstYear, selectedYear);
      lastYear = Math.max(lastYear, selectedYear);
    }
    firstYear = Math.min(firstYear, viewYear);
    lastYear = Math.max(lastYear, viewYear);

    const previousValue = Number(entry.yearSelect.value);
    entry.yearSelect.innerHTML = '';

    for (let year = firstYear; year <= lastYear; year += 1) {
      const option = document.createElement('option');
      option.value = String(year);
      option.textContent = String(year);
      entry.yearSelect.appendChild(option);
    }

    entry.yearSelect.value = String(Number.isFinite(previousValue) ? previousValue : viewYear);
    if (!entry.yearSelect.value) {
      entry.yearSelect.value = String(viewYear);
    }
  };

  const render = (entry) => {
    const year = entry.view.getFullYear();
    const month = entry.view.getMonth();
    const minDate = parseISO(entry.input.min);
    const maxDate = parseISO(entry.input.max);

    rebuildYearOptions(entry);
    entry.monthSelect.value = String(month);
    entry.yearSelect.value = String(year);
    entry.daysEl.innerHTML = '';

    const first = new Date(year, month, 1);
    const mondayIndex = (first.getDay() + 6) % 7;
    const start = new Date(year, month, 1 - mondayIndex);
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    for (let index = 0; index < 42; index += 1) {
      const current = new Date(start.getFullYear(), start.getMonth(), start.getDate() + index);
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'global-date-calendar-day';
      button.textContent = String(current.getDate());
      button.setAttribute('aria-label', formatLong(current));

      if (current.getMonth() !== month) {
        button.classList.add('outside');
      }
      if (sameDay(current, today)) {
        button.classList.add('today');
      }
      if (sameDay(current, entry.selected)) {
        button.classList.add('selected');
      }

      const unavailable = isBefore(current, minDate) || isAfter(current, maxDate);
      if (unavailable) {
        button.disabled = true;
      }

      button.addEventListener('click', () => {
        if (button.disabled) {
          return;
        }
        entry.selected = new Date(
          current.getFullYear(),
          current.getMonth(),
          current.getDate()
        );
        entry.input.value = toISO(entry.selected);
        entry.view = new Date(entry.selected.getFullYear(), entry.selected.getMonth(), 1);
        updateDisplay(entry);
        render(entry);
        dispatchValueEvents(entry.input);
        closeCalendar(entry);
      });

      entry.daysEl.appendChild(button);
    }

    if (entry.calendar.classList.contains('open')) {
      requestAnimationFrame(() => positionCalendar(entry));
    }
  };

  const openCalendar = (entry) => {
    if (entry.input.disabled || entry.input.readOnly) {
      return;
    }

    updateDisplay(entry);
    entry.selected = parseISO(entry.input.value);
    entry.view = entry.selected
      ? new Date(entry.selected.getFullYear(), entry.selected.getMonth(), 1)
      : new Date(new Date().getFullYear(), new Date().getMonth(), 1);

    closeAll(entry);
    render(entry);
    entry.calendar.classList.add('open');
    entry.trigger.setAttribute('aria-expanded', 'true');
    openedEntry = entry;
    requestAnimationFrame(() => positionCalendar(entry));
  };

  const enhanceDateInput = (input) => {
    if (!(input instanceof HTMLInputElement)) {
      return;
    }
    if (input.type !== 'date') {
      return;
    }
    if (input.dataset.globalDateReady === '1') {
      return;
    }
    if (input.closest('[data-no-global-calendar]')) {
      return;
    }

    input.dataset.globalDateReady = '1';
    input.classList.add('global-date-native');

    const wrapper = document.createElement('div');
    wrapper.className = 'global-date-picker';

    if (input.style.minWidth) {
      wrapper.style.minWidth = input.style.minWidth;
    }
    if (input.style.maxWidth) {
      wrapper.style.maxWidth = input.style.maxWidth;
    }

    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'global-date-trigger';
    trigger.setAttribute('aria-haspopup', 'dialog');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.innerHTML = `
      <span class="global-date-copy">
        <span class="global-date-caption"></span>
        <span class="global-date-value empty">Wybierz datę</span>
      </span>
      <span class="global-date-icon" aria-hidden="true"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/></svg></span>`;
    wrapper.appendChild(trigger);

    const calendar = createCalendarMarkup();
    document.body.appendChild(calendar);

    const monthSelect = calendar.querySelector('[data-global-month]');
    const yearSelect = calendar.querySelector('[data-global-year]');
    const daysEl = calendar.querySelector('[data-global-days]');
    const captionEl = trigger.querySelector('.global-date-caption');
    const valueEl = trigger.querySelector('.global-date-value');

    months.forEach((monthName, index) => {
      const option = document.createElement('option');
      option.value = String(index);
      option.textContent = monthName;
      monthSelect.appendChild(option);
    });

    const selected = parseISO(input.value);
    const entry = {
      input,
      wrapper,
      trigger,
      calendar,
      monthSelect,
      yearSelect,
      daysEl,
      captionEl,
      valueEl,
      selected,
      view: selected
        ? new Date(selected.getFullYear(), selected.getMonth(), 1)
        : new Date(new Date().getFullYear(), new Date().getMonth(), 1),
    };

    entries.add(entry);
    captionEl.textContent = getCaption(input);
    syncDisabledState(entry);
    updateDisplay(entry);
    render(entry);

    trigger.addEventListener('click', () => {
      if (calendar.classList.contains('open')) {
        closeCalendar(entry);
      } else {
        openCalendar(entry);
      }
    });

    monthSelect.addEventListener('change', () => {
      entry.view = new Date(Number(yearSelect.value), Number(monthSelect.value), 1);
      render(entry);
    });

    yearSelect.addEventListener('change', () => {
      entry.view = new Date(Number(yearSelect.value), Number(monthSelect.value), 1);
      render(entry);
    });

    calendar.querySelector('[data-global-prev]').addEventListener('click', () => {
      entry.view = new Date(entry.view.getFullYear(), entry.view.getMonth() - 1, 1);
      render(entry);
    });

    calendar.querySelector('[data-global-next]').addEventListener('click', () => {
      entry.view = new Date(entry.view.getFullYear(), entry.view.getMonth() + 1, 1);
      render(entry);
    });

    calendar.querySelector('[data-global-today]').addEventListener('click', () => {
      const now = new Date();
      const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
      const minDate = parseISO(input.min);
      const maxDate = parseISO(input.max);
      if (isBefore(today, minDate) || isAfter(today, maxDate)) {
        return;
      }

      entry.selected = today;
      input.value = toISO(today);
      entry.view = new Date(today.getFullYear(), today.getMonth(), 1);
      updateDisplay(entry);
      render(entry);
      dispatchValueEvents(input);
      closeCalendar(entry);
    });

    calendar.querySelector('[data-global-clear]').addEventListener('click', () => {
      entry.selected = null;
      input.value = '';
      updateDisplay(entry);
      render(entry);
      dispatchValueEvents(input);
      closeCalendar(entry);
    });

    input.addEventListener('input', () => {
      updateDisplay(entry);
      entry.selected = parseISO(input.value);
      if (entry.selected) {
        entry.view = new Date(entry.selected.getFullYear(), entry.selected.getMonth(), 1);
      }
      render(entry);
    });

    input.addEventListener('change', () => {
      updateDisplay(entry);
      render(entry);
    });

    input.addEventListener('invalid', () => {
      trigger.focus();
      openCalendar(entry);
    });

    input.form?.addEventListener('reset', () => {
      setTimeout(() => {
        updateDisplay(entry);
        entry.selected = parseISO(input.value);
        render(entry);
      }, 0);
    });
  };

  const enhanceWithin = (root) => {
    if (root instanceof HTMLInputElement) {
      enhanceDateInput(root);
    }
    if (!(root instanceof Element || root instanceof Document)) {
      return;
    }
    root.querySelectorAll('input[type="date"]').forEach(enhanceDateInput);
  };

  const start = () => {
    enhanceWithin(document);

    const observer = new MutationObserver((mutations) => {
      mutations.forEach((mutation) => {
        mutation.addedNodes.forEach((node) => {
          if (node.nodeType === Node.ELEMENT_NODE) {
            enhanceWithin(node);
          }
        });

        if (mutation.type === 'attributes' && mutation.target instanceof HTMLInputElement) {
          const input = mutation.target;
          const entry = [...entries].find((item) => item.input === input);
          if (!entry) {
            return;
          }
          syncDisabledState(entry);
          updateDisplay(entry);
          render(entry);
        }
      });
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['disabled', 'readonly', 'min', 'max', 'value'],
    });
  };

  document.addEventListener('click', (event) => {
    if (!openedEntry) {
      return;
    }
    const insideCalendar = openedEntry.calendar.contains(event.target);
    const insideTrigger = openedEntry.trigger.contains(event.target);
    if (!insideCalendar && !insideTrigger) {
      closeCalendar(openedEntry);
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && openedEntry) {
      const trigger = openedEntry.trigger;
      closeCalendar(openedEntry);
      trigger.focus();
    }
  });

  window.addEventListener('resize', () => openedEntry && positionCalendar(openedEntry));
  window.addEventListener('scroll', () => openedEntry && positionCalendar(openedEntry), true);

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
