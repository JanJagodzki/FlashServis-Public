(() => {
  const hiddenInput = document.getElementById('execution-date');
  const displayButton = document.getElementById('date-display');
  const displayValue = document.getElementById('date-display-value');
  const popover = document.getElementById('calendar-popover');
  const daysContainer = document.getElementById('calendar-days');
  const monthSelect = document.getElementById('calendar-month-select');
  const yearSelect = document.getElementById('calendar-year-select');
  const prevBtn = document.getElementById('calendar-prev');
  const nextBtn = document.getElementById('calendar-next');
  const todayBtn = document.getElementById('calendar-today');
  const clearBtn = document.getElementById('calendar-clear');
  const summary = document.getElementById('calendar-summary');
  const summaryText = document.getElementById('calendar-summary-text');

  const monthNames = [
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

  const monthNamesGenitive = [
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

  const weekdayNames = [
    'niedziela',
    'poniedziałek',
    'wtorek',
    'środa',
    'czwartek',
    'piątek',
    'sobota',
  ];

  const parseISO = (value) => {
    if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      return null;
    }

    const [year, month, day] = value.split('-').map(Number);
    const date = new Date(year, month - 1, day);

    return Number.isNaN(date.getTime()) ? null : date;
  };

  const toISO = (date) => {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');

    return `${year}-${month}-${day}`;
  };

  const sameDay = (a, b) =>
    a &&
    b &&
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate();

  const formatLong = (date) =>
    `${weekdayNames[date.getDay()]}, ${date.getDate()} ${monthNamesGenitive[date.getMonth()]} ${date.getFullYear()}`;

  /*
    Portal: kalendarz trafia bezpośrednio do body.
    Dzięki temu nie jest przycinany ani przykrywany przez rodziców formularza.
  */
  document.body.appendChild(popover);

  let selectedDate = parseISO(hiddenInput.value);
  let viewDate = selectedDate
    ? new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
    : new Date(new Date().getFullYear(), new Date().getMonth(), 1);

  monthNames.forEach((month, index) => {
    const option = document.createElement('option');
    option.value = String(index);
    option.textContent = month;
    monthSelect.appendChild(option);
  });

  const currentYear = new Date().getFullYear();
  const selectedYear = selectedDate?.getFullYear() || currentYear;
  const minYear = Math.min(2000, selectedYear - 5);
  const maxYear = Math.max(2050, selectedYear + 20);

  for (let year = minYear; year <= maxYear; year++) {
    const option = document.createElement('option');
    option.value = String(year);
    option.textContent = String(year);
    yearSelect.appendChild(option);
  }

  const updateDisplay = () => {
    if (!selectedDate) {
      displayValue.textContent = 'Kliknij, aby wybrać datę';
      displayValue.classList.add('empty');
      summary.classList.remove('visible');
      summaryText.textContent = '';
      return;
    }

    const text = formatLong(selectedDate);

    displayValue.textContent = text;
    displayValue.classList.remove('empty');
    summaryText.textContent = `Wybrano: ${text}`;
    summary.classList.add('visible');
  };

  const positionCalendar = () => {
    const padding = 10;
    const rect = displayButton.getBoundingClientRect();

    const width = Math.min(460, Math.max(300, window.innerWidth - padding * 2));

    popover.style.width = `${width}px`;

    const height = popover.offsetHeight;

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

      const below = window.innerHeight - rect.bottom - padding;
      const above = rect.top - padding;

      if (below >= height || below >= above) {
        top = Math.min(
          rect.bottom + 9,
          Math.max(padding, window.innerHeight - height - padding)
        );
      } else {
        top = Math.max(padding, rect.top - height - 9);
      }
    }

    popover.style.left = `${Math.round(left)}px`;
    popover.style.top = `${Math.round(top)}px`;
  };

  const render = () => {
    const year = viewDate.getFullYear();
    const month = viewDate.getMonth();

    monthSelect.value = String(month);
    yearSelect.value = String(year);

    daysContainer.innerHTML = '';

    const firstDay = new Date(year, month, 1);
    const mondayIndex = (firstDay.getDay() + 6) % 7;
    const startDate = new Date(year, month, 1 - mondayIndex);
    const today = new Date();

    for (let index = 0; index < 42; index++) {
      const current = new Date(
        startDate.getFullYear(),
        startDate.getMonth(),
        startDate.getDate() + index
      );

      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'calendar-day';
      button.textContent = current.getDate();
      button.setAttribute('aria-label', formatLong(current));

      if (current.getMonth() !== month) {
        button.classList.add('outside');
      }

      if (sameDay(current, today)) {
        button.classList.add('today');
      }

      if (sameDay(current, selectedDate)) {
        button.classList.add('selected');
      }

      button.addEventListener('click', () => {
        selectedDate = new Date(current.getFullYear(), current.getMonth(), current.getDate());

        hiddenInput.value = toISO(selectedDate);
        viewDate = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1);

        updateDisplay();
        render();
        closeCalendar();
      });

      daysContainer.appendChild(button);
    }

    if (popover.classList.contains('open')) {
      requestAnimationFrame(positionCalendar);
    }
  };

  const openCalendar = () => {
    popover.classList.add('open');
    displayButton.setAttribute('aria-expanded', 'true');

    requestAnimationFrame(positionCalendar);
  };

  const closeCalendar = () => {
    popover.classList.remove('open');
    displayButton.setAttribute('aria-expanded', 'false');
  };

  displayButton.addEventListener('click', () => {
    popover.classList.contains('open') ? closeCalendar() : openCalendar();
  });

  monthSelect.addEventListener('change', () => {
    viewDate = new Date(Number(yearSelect.value), Number(monthSelect.value), 1);

    render();
  });

  yearSelect.addEventListener('change', () => {
    viewDate = new Date(Number(yearSelect.value), Number(monthSelect.value), 1);

    render();
  });

  prevBtn.addEventListener('click', () => {
    viewDate = new Date(viewDate.getFullYear(), viewDate.getMonth() - 1, 1);

    render();
  });

  nextBtn.addEventListener('click', () => {
    viewDate = new Date(viewDate.getFullYear(), viewDate.getMonth() + 1, 1);

    render();
  });

  todayBtn.addEventListener('click', () => {
    const now = new Date();

    selectedDate = new Date(now.getFullYear(), now.getMonth(), now.getDate());

    hiddenInput.value = toISO(selectedDate);
    viewDate = new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1);

    updateDisplay();
    render();
    closeCalendar();
  });

  clearBtn.addEventListener('click', () => {
    selectedDate = null;
    hiddenInput.value = '';

    updateDisplay();
    render();
    closeCalendar();
  });

  document.addEventListener('click', (event) => {
    const insideButton = displayButton.contains(event.target);
    const insideCalendar = popover.contains(event.target);

    if (!insideButton && !insideCalendar) {
      closeCalendar();
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      closeCalendar();
      displayButton.focus();
    }
  });

  window.addEventListener('resize', () => {
    if (popover.classList.contains('open')) {
      positionCalendar();
    }
  });

  window.addEventListener(
    'scroll',
    () => {
      if (popover.classList.contains('open')) {
        positionCalendar();
      }
    },
    true
  );

  updateDisplay();
  render();
})();
