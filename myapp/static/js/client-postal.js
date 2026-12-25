document.addEventListener('DOMContentLoaded', () => {
  const postal = document.getElementById('postal_code');
  const city = document.getElementById('city');
  const county = document.getElementById('county');
  const voiv = document.getElementById('voivodeship');
  if (!postal || !city || !county || !voiv) {
    return;
  }
  const form = postal.form;
  const message = document.createElement('small');
  message.setAttribute('role', 'status');
  message.style.display = 'block';
  postal.after(message);
  let sequence = 0,
    controller,
    loading = false;
  let lastCode = postal.value.replace(/\D/g, '');
  const norm = (value) => value.trim().toLocaleLowerCase('pl');
  const format = (value) => {
    const digits = value.replace(/\D/g, '').slice(0, 5);
    return digits.length > 2 ? digits.slice(0, 2) + '-' + digits.slice(2) : digits;
  };
  const select = (element, value) => {
    if (!Array.from(element.options).some((o) => o.value === value)) {
      element.add(new Option(value, value));
    }
    element.value = value;
  };
  const apply = (row) => {
    select(county, row.Powiat);
    select(voiv, row['Województwo']);
    city.setCustomValidity('');
    message.textContent = 'Miejscowość, powiat i województwo dopasowane.';
  };
  const manualCity = (value) => {
    const option = new Option(value || '-- wpisz miejscowość --', value || '', true, true);
    city.replaceChildren(option);
    let input = document.getElementById('postal-manual-city');
    if (!input) {
      input = document.createElement('input');
      input.id = 'postal-manual-city';
      input.type = 'text';
      input.className = 'form-control';
      input.placeholder = 'Miejscowość';
      input.setAttribute('aria-label', 'Miejscowość spoza słownika');
      city.after(input);
    }
    input.oninput = () => {
      option.value = input.value;
      option.textContent = input.value;
    };
    input.value = value || '';
    input.hidden = false;
  };
  async function lookup(initial = false) {
    const token = ++sequence;
    controller?.abort();
    controller = new AbortController();
    postal.value = format(postal.value);
    const code = postal.value;
    const previousCity = city.value;
    const previousCounty = county.value,
      previousVoiv = voiv.value;
    const changed = lastCode !== code.replace(/\D/g, '');
    lastCode = code.replace(/\D/g, '');
    city.disabled = false;
    loading = false;
    city.setCustomValidity('');
    if (!/^\d{2}-\d{3}$/.test(code)) {
      message.textContent = 'Wpisz pełny kod pocztowy.';
      return;
    }
    loading = true;
    message.textContent = 'Sprawdzanie kodu…';
    try {
      const response = await fetch('/suggest_miejscowosci', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ postal_code: code }),
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error('lookup');
      }
      const rows = await response.json();
      if (token !== sequence) {
        return;
      }
      const manual = document.getElementById('postal-manual-city');
      if (manual) {
        manual.hidden = true;
      }
      if (!rows.length) {
        manualCity(previousCity);
        message.textContent = 'Brak kodu w słowniku. Sprawdź i wpisz dane adresowe ręcznie.';
        return;
      }
      city.replaceChildren(new Option('-- wybierz miejscowość --', ''));
      rows.forEach((row) => {
        const option = new Option(
          `${row['Miejscowość']}, gm. ${row.Gmina}, pow. ${row.Powiat} (${row['Województwo']})`,
          row['Miejscowość']
        );
        option.postalRow = row;
        city.add(option);
      });
      let matches = Array.from(city.options).filter(
        (o) => o.postalRow && norm(o.value) === norm(previousCity)
      );
      if (matches.length > 1) {
        matches = matches.filter(
          (o) =>
            norm(o.postalRow.Powiat) === norm(previousCounty) &&
            norm(o.postalRow['Województwo']) === norm(previousVoiv)
        );
      }
      if (matches.length === 1) {
        matches[0].selected = true;
        apply(matches[0].postalRow);
      } else if (rows.length === 1 && (!initial || !previousCity)) {
        city.selectedIndex = 1;
        apply(rows[0]);
      } else {
        if (changed) {
          county.value = '';
          voiv.value = '';
        }
        city.setCustomValidity('Wybierz miejscowość dla tego kodu.');
        message.textContent =
          'Wybierz miejscowość, aby ustawić właściwy powiat i województwo.';
      }
    } catch (error) {
      if (error.name === 'AbortError' || token !== sequence) {
        return;
      }
      city.setCustomValidity('Nie udało się sprawdzić kodu. Wpisz go ponownie.');
      message.textContent = 'Nie udało się sprawdzić kodu. Wpisz go ponownie.';
    } finally {
      if (token === sequence) {
        loading = false;
      }
    }
  }
  postal.addEventListener('input', () => lookup());
  city.addEventListener('change', () => {
    const row = city.selectedOptions[0]?.postalRow;
    if (row) {
      apply(row);
    } else {
      city.setCustomValidity('Wybierz miejscowość dla tego kodu.');
    }
  });
  form.addEventListener('submit', (event) => {
    if (loading) {
      event.preventDefault();
      message.textContent = 'Poczekaj na sprawdzenie kodu i zapisz ponownie.';
    }
  });
  if (postal.value) {
    lookup(true);
  }
});
