document.addEventListener('DOMContentLoaded', function () {
  const voiv = document.getElementById('region');
  const county = document.getElementById('county');

  async function refreshCounties() {
    const woj = voiv.value;
    if (!woj) {
      county.innerHTML = '<option value="">---</option>';
      return;
    }
    const res = await fetch('/powiaty_dla_woj', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ wojewodztwo: woj }),
    });
    const list = await res.json();
    const selected = document.body.dataset.county;
    county.innerHTML = '<option value="">---</option>';
    list.forEach((p) => {
      const opt = document.createElement('option');
      opt.value = p;
      opt.textContent = p;
      if (p === selected) {
        opt.selected = true;
      }
      county.appendChild(opt);
    });
  }

  // Załaduj powiaty przy starcie, jeśli województwo wybrane
  if (voiv && voiv.value && (!county || county.options.length <= 1)) {
    refreshCounties();
  }
  voiv?.addEventListener('change', refreshCounties);
});

(() => {
  const selected = new Map(); // jobId -> clientName
  const listEl = document.getElementById('selected-jobs-list');
  const selectAll = document.getElementById('check-all');
  const panel = document.getElementById('bulk-set-panel');

  // jeśli panel jest poza viewportem w innym layoucie, można przełączyć na position:sticky
  // panel.style.position = 'sticky'; panel.style.top = '90px';

  let saving = false;
  const addButton = document.getElementById('btn-add-to-set');
  const setSelect = document.getElementById('bulk-set-select');
  const clearButton = document.getElementById('clear-selected-jobs');
  function refreshList() {
    listEl.replaceChildren();
    for (const [id, name] of selected) {
      const li = document.createElement('li');
      const text = document.createElement('span');
      text.textContent = name;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = '×';
      remove.setAttribute('aria-label', 'Odznacz: ' + name);
      remove.disabled = saving;
      remove.onclick = () => {
        selected.delete(id);
        document.querySelectorAll('.job-select').forEach((chk) => {
          if (chk.value === id) {
            chk.checked = false;
          }
        });
        refreshList();
      };
      li.append(text, remove);
      listEl.appendChild(li);
    }
    document.getElementById('selected-jobs-count').textContent = String(selected.size);
    addButton.disabled = saving || !selected.size || !setSelect.value;
    clearButton.disabled = saving || !selected.size;
    setSelect.disabled = saving;
    const boxes = Array.from(document.querySelectorAll('.job-select'));
    if (selectAll) {
      selectAll.checked = boxes.length > 0 && boxes.every((chk) => chk.checked);
      selectAll.indeterminate = boxes.some((chk) => chk.checked) && !selectAll.checked;
      selectAll.disabled = saving;
    }
    boxes.forEach((chk) => {
      chk.disabled = saving;
    });
  }
  clearButton.addEventListener('click', () => {
    selected.clear();
    document.querySelectorAll('.job-select').forEach((chk) => {
      chk.checked = false;
    });
    refreshList();
  });
  setSelect.addEventListener('change', refreshList);
  document
    .querySelectorAll('.job-select:checked')
    .forEach((chk) => selected.set(chk.value, chk.dataset.client || ''));
  refreshList();

  // pojedyncze checkboxy
  document.addEventListener('change', (e) => {
    const chk = e.target.closest('.job-select');
    if (!chk) {
      return;
    }
    const id = chk.value;
    const name = chk.dataset.client || '';
    if (chk.checked) {
      selected.set(id, name);
    } else {
      selected.delete(id);
    }
    refreshList();
  });

  // zaznacz/odznacz wszystkie
  selectAll?.addEventListener('change', () => {
    document.querySelectorAll('.job-select').forEach((chk) => {
      chk.checked = selectAll.checked;
      const id = chk.value;
      const name = chk.dataset.client || '';
      if (chk.checked) {
        selected.set(id, name);
      } else {
        selected.delete(id);
      }
    });
    refreshList();
  });

  // wyślij do backendu
  document.getElementById('btn-add-to-set')?.addEventListener('click', async () => {
    const setId = document.getElementById('bulk-set-select')?.value;
    if (!setId) {
      alert('Wybierz zestaw.');
      return;
    }
    const jobIds = Array.from(selected.keys());
    if (jobIds.length === 0) {
      alert('Zaznacz co najmniej jeden serwis.');
      return;
    }

    if (saving) {
      return;
    }
    saving = true;
    addButton.textContent = 'Dodawanie…';
    refreshList();
    try {
      const res = await fetch('/service_jobs/add_to_set', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ set_id: parseInt(setId, 10), job_ids: jobIds.map(Number) }),
      });
      const js = await res.json();
      if (!res.ok || !js.success) {
        throw new Error(js.error || 'Błąd');
      }

      alert(`✅ Dodano ${js.updated} pozycji do zestawu.`);
      location.reload();
    } catch (e) {
      console.error(e);
      alert(e.message || '❌ Nie udało się dodać do zestawu.');
    } finally {
      saving = false;
      addButton.textContent = 'Dodaj do zestawu';
      refreshList();
    }
  });
})();
