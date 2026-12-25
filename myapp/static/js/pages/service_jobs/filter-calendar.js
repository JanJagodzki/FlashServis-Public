(() => {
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

  const weekdays = [
    'niedziela',
    'poniedziałek',
    'wtorek',
    'środa',
    'czwartek',
    'piątek',
    'sobota',
  ];

  const calendars = [];

  const parseISO = (value) => {
    if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      return null;
    }

    const [year, month, day] = value.split('-').map(Number);
    const date = new Date(year, month - 1, day);

    return Number.isNaN(date.getTime()) ? null : date;
  };

  const toISO = (date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

  const sameDay = (a, b) =>
    a &&
    b &&
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate();

  const formatLong = (date) =>
    `${weekdays[date.getDay()]}, ${date.getDate()} ${monthsGenitive[date.getMonth()]} ${date.getFullYear()}`;

  const closeCalendar = (entry) => {
    entry.calendar.classList.remove('open');
    entry.trigger.setAttribute('aria-expanded', 'false');
  };

  const closeAll = (exceptCalendar) => {
    calendars.forEach((entry) => {
      if (entry.calendar !== exceptCalendar) {
        closeCalendar(entry);
      }
    });
  };

  const positionCalendar = (entry) => {
    const { trigger, calendar } = entry;
    const padding = 10;
    const rect = trigger.getBoundingClientRect();

    const width = Math.min(460, Math.max(300, window.innerWidth - padding * 2));

    calendar.style.width = `${width}px`;

    const height = calendar.offsetHeight;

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

    calendar.style.left = `${Math.round(left)}px`;
    calendar.style.top = `${Math.round(top)}px`;
  };

  document.querySelectorAll('[data-date-picker]').forEach((root) => {
    const input = root.querySelector('input[type="hidden"]');
    const trigger = root.querySelector('[data-date-trigger]');
    const valueEl = root.querySelector('[data-date-value]');
    const calendar = root.querySelector('[data-date-calendar]');
    const monthSelect = calendar.querySelector('[data-calendar-month-select]');
    const yearSelect = calendar.querySelector('[data-calendar-year-select]');
    const daysEl = calendar.querySelector('[data-calendar-days]');
    const prevButton = calendar.querySelector('[data-calendar-prev]');
    const nextButton = calendar.querySelector('[data-calendar-next]');
    const todayButton = calendar.querySelector('[data-calendar-today]');
    const clearButton = calendar.querySelector('[data-calendar-clear]');

    /*
      Portal: kalendarz trafia bezpośrednio do body.
      Dzięki temu nie podlega warstwom tworzonym przez full-bleed,
      transform, overflow ani backdrop-filter.
    */
    document.body.appendChild(calendar);

    const entry = { root, input, trigger, calendar };
    calendars.push(entry);

    let selected = parseISO(input.value);
    let view = selected
      ? new Date(selected.getFullYear(), selected.getMonth(), 1)
      : new Date(new Date().getFullYear(), new Date().getMonth(), 1);

    months.forEach((month, index) => {
      const option = document.createElement('option');
      option.value = String(index);
      option.textContent = month;
      monthSelect.appendChild(option);
    });

    const currentYear = new Date().getFullYear();
    const selectedYear = selected?.getFullYear() || currentYear;
    const minimumYear = Math.min(2000, selectedYear - 5);
    const maximumYear = Math.max(2050, selectedYear + 20);

    for (let year = minimumYear; year <= maximumYear; year++) {
      const option = document.createElement('option');
      option.value = String(year);
      option.textContent = String(year);
      yearSelect.appendChild(option);
    }

    const updateDisplay = () => {
      if (!selected) {
        valueEl.textContent = valueEl.dataset.placeholder;
        valueEl.classList.add('empty');
        return;
      }

      valueEl.textContent = formatLong(selected);
      valueEl.classList.remove('empty');
    };

    const render = () => {
      const year = view.getFullYear();
      const month = view.getMonth();

      monthSelect.value = String(month);
      yearSelect.value = String(year);
      daysEl.innerHTML = '';

      const first = new Date(year, month, 1);
      const mondayIndex = (first.getDay() + 6) % 7;
      const start = new Date(year, month, 1 - mondayIndex);
      const today = new Date();

      for (let index = 0; index < 42; index++) {
        const current = new Date(
          start.getFullYear(),
          start.getMonth(),
          start.getDate() + index
        );

        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'filter-calendar-day';
        button.textContent = current.getDate();
        button.setAttribute('aria-label', formatLong(current));

        if (current.getMonth() !== month) {
          button.classList.add('outside');
        }

        if (sameDay(current, today)) {
          button.classList.add('today');
        }

        if (sameDay(current, selected)) {
          button.classList.add('selected');
        }

        button.addEventListener('click', () => {
          selected = new Date(current.getFullYear(), current.getMonth(), current.getDate());

          input.value = toISO(selected);
          view = new Date(selected.getFullYear(), selected.getMonth(), 1);

          updateDisplay();
          render();
          closeCalendar(entry);
        });

        daysEl.appendChild(button);
      }

      if (calendar.classList.contains('open')) {
        requestAnimationFrame(() => positionCalendar(entry));
      }
    };

    const openCalendar = () => {
      closeAll(calendar);
      calendar.classList.add('open');
      trigger.setAttribute('aria-expanded', 'true');

      requestAnimationFrame(() => positionCalendar(entry));
    };

    trigger.addEventListener('click', () => {
      if (calendar.classList.contains('open')) {
        closeCalendar(entry);
      } else {
        openCalendar();
      }
    });

    monthSelect.addEventListener('change', () => {
      view = new Date(Number(yearSelect.value), Number(monthSelect.value), 1);
      render();
    });

    yearSelect.addEventListener('change', () => {
      view = new Date(Number(yearSelect.value), Number(monthSelect.value), 1);
      render();
    });

    prevButton.addEventListener('click', () => {
      view = new Date(view.getFullYear(), view.getMonth() - 1, 1);
      render();
    });

    nextButton.addEventListener('click', () => {
      view = new Date(view.getFullYear(), view.getMonth() + 1, 1);
      render();
    });

    todayButton.addEventListener('click', () => {
      const now = new Date();

      selected = new Date(now.getFullYear(), now.getMonth(), now.getDate());

      input.value = toISO(selected);
      view = new Date(selected.getFullYear(), selected.getMonth(), 1);

      updateDisplay();
      render();
      closeCalendar(entry);
    });

    clearButton.addEventListener('click', () => {
      selected = null;
      input.value = '';
      updateDisplay();
      render();
      closeCalendar(entry);
    });

    updateDisplay();
    render();
  });

  document.addEventListener('click', (event) => {
    const insidePicker = event.target.closest('[data-date-picker]');
    const insideCalendar = event.target.closest('[data-date-calendar]');

    if (!insidePicker && !insideCalendar) {
      closeAll();
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      closeAll();
    }
  });

  window.addEventListener('resize', () => {
    calendars.forEach((entry) => {
      if (entry.calendar.classList.contains('open')) {
        positionCalendar(entry);
      }
    });
  });

  window.addEventListener(
    'scroll',
    () => {
      calendars.forEach((entry) => {
        if (entry.calendar.classList.contains('open')) {
          positionCalendar(entry);
        }
      });
    },
    true
  );
})();
