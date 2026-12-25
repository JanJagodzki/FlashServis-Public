function openProductModal() {
  resetEquipmentForm();
  const title = document.getElementById('productModalTitle');
  if (title) {
    title.textContent = 'Dodaj sprzęt';
  }
  document.getElementById('newProductModal').style.display = 'flex';
}
function closeProductModal() {
  document.getElementById('newProductModal').style.display = 'none';
  document.getElementById('schematyContainer').innerHTML = '';
}
function openSchematList() {
  document.getElementById('schematListModal').style.display = 'block';
}
function closeSchematList() {
  document.getElementById('schematListModal').style.display = 'none';
}

function toggleServiceCols(on) {
  document.getElementById('newEquipmentForm').classList.toggle('hide-plan', !on);
}
function toggleDateInput(chk) {
  const cell = chk.closest('td');
  const date = cell.querySelector('.suggested-date');
  const hid = cell.querySelector('input[name="plan_main_idx[]"]');
  if (date) {
    date.disabled = !chk.checked;
  }
  if (hid) {
    hid.disabled = !chk.checked;
  }
}

// openAddModal:
function resetEquipmentForm() {
  const idField = document.getElementById('equipmentIdField');
  if (idField) {
    idField.value = '';
  }

  // zresetuj formularz i pole na schematy
  const form = document.getElementById('newEquipmentForm');
  if (form) {
    form.reset();
  }

  const box = document.getElementById('schematyContainer');
  if (box) {
    box.innerHTML = '';
  }

  // domyślnie pokazujemy kolumny planowania
  try {
    toggleServiceCols(true);
  } catch (e) {}
}

function openAddModal() {
  resetEquipmentForm();
  document.getElementById('equipmentModal').style.display = 'block';
  if (!openAddModal.loaded) {
    fetch('/equipment_templates_json')
      .then((r) => r.json())
      .then((data) => {
        templates = data;
        fillTemplateTable();
      });
    openAddModal.loaded = true;
  }
}

function closeModal() {
  document.getElementById('equipmentModal').style.display = 'none';
}
function fillTemplateTable() {
  const tbody = document.getElementById('tmplBody');
  tbody.innerHTML = '';
  templates.forEach((t, idx) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td data-look="text-align-center">${idx + 1}</td>
      <td>${t.name}</td>
      <td>${t.eq_type || ''}</td>
      <td>${t.descs.map((d) => d.name).join('<br>')}</td>
      <td data-look="text-align-center">
        <button class="btn btn-success btn-sm" data-action="useTemplate" data-argument="${t.id}">+</button>
      </td>`;
    tbody.appendChild(tr);
  });
}

function addOneSchemat(obj) {
  schematCount += 1;
  const idx = schematCount;

  // 1) przygotuj container
  const fs = document.createElement('fieldset');
  fs.dataset.idx = idx - 1;
  fs.innerHTML = `
    <legend>Schemat ${idx} do ${obj.name}</legend>
    <table class="table">
      <thead>
        <tr>
          <th>Nazwa</th><th>Częstotliwość</th>
          <th>Cena</th><th>Zaplanuj serwis</th>
        </tr>
      </thead>
      <tbody></tbody>
    </table>`;
  const tbody = fs.querySelector('tbody');

  // 2) wiersz główny
  tbody.insertAdjacentHTML(
    'beforeend',
    filterRow(obj.name, obj.interval, obj.price, obj.next_date)
  );
  const planCell = tbody.querySelector('tr:last-child .plan-col');
  if (planCell) {
    const hidden = planCell.querySelector('input[name="plan_main_idx[]"]');
    // indeks w obrębie TYLKO głównych pozycji (0..N-1)
    const pos =
      document.querySelectorAll('#schematyContainer .plan-col input[name="plan_service[]"]')
        .length - 1;
    if (hidden) {
      hidden.value = pos;
    }
  }
  if (!obj.children) {
    const key = obj.name.toLowerCase();
    if (key === 'serwis całkowity') {
      tbody.insertAdjacentHTML(
        'beforeend',
        priceOnlyRow('WYMIANA FILTRA DOLNEGO', '', '', '')
      );
      tbody.insertAdjacentHTML(
        'beforeend',
        priceOnlyRow('WYMIANA FILTRA GÓRNEGO', '', '', '')
      );
    } else if (key === 'serwis dolny') {
      tbody.insertAdjacentHTML(
        'beforeend',
        priceOnlyRow('WYMIANA FILTRA DOLNEGO', '', '', '')
      );
    }
  }

  if (obj.children) {
    obj.children.forEach((ch) => {
      tbody.insertAdjacentHTML(
        'beforeend',
        priceOnlyRow(ch.name, ch.price, ch.interval || '', '')
      );
    });
  }

  const rowInputs = fs.querySelectorAll('[name="schemat_name[]"]');
  [obj, ...(obj.children || [])].forEach((item, index) => {
    if (!rowInputs[index]) {
      return;
    }
    const hiddenId = document.createElement('input');
    hiddenId.type = 'hidden';
    hiddenId.name = 'schemat_id[]';
    hiddenId.value = item.id || '';
    rowInputs[index].parentElement.appendChild(hiddenId);
  });
  // Include empty ids for auto-generated filter rows too.
  rowInputs.forEach((input) => {
    if (!input.parentElement.querySelector('[name="schemat_id[]"]')) {
      const hiddenId = document.createElement('input');
      hiddenId.type = 'hidden';
      hiddenId.name = 'schemat_id[]';
      input.parentElement.appendChild(hiddenId);
    }
  });
  document.getElementById('schematyContainer').appendChild(fs);
  document
    .querySelectorAll('#schematyContainer .plan-col input[name="plan_service[]"]')
    .forEach((check, index) => {
      check.closest('td').querySelector('[name="plan_main_idx[]"]').value = index;
    });
  toggleServiceCols(true);

  const editorScroll = document.getElementById('equipmentEditorScroll');
  if (editorScroll) {
    requestAnimationFrame(() => {
      fs.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
  }
}

function isMain(n) {
  return MAIN_NAMES.includes(n.toLowerCase());
}
