function addServiceRow() {
  const tbody = document.querySelector('#serviceJobModal #serviceLinesTableBody');
  if (!tbody) {
    return;
  }
  const tr = document.createElement('tr');
  tr.innerHTML = `
    <td><input type="text" class="form-control" name="line_name" placeholder="Nazwa usługi"></td>
    <td>
      <div class="input-group">
        <input type="number" step="0.01" class="form-control text-end" name="line_price" value="0.00">
        <span class="input-group-text">PLN</span>
        <button type="button" class="btn btn-outline-danger btn-sm" data-action="remove-line">Usuń</button>
      </div>
    </td>`;
  tbody.appendChild(tr);
  recalcSchemaTotal();
}

function appendServiceLine(name, price) {
  const tbody = document.querySelector('#serviceJobModal #serviceLinesTableBody');
  if (!tbody) {
    return;
  }
  const tr = document.createElement('tr');
  tr.innerHTML = `
    <td><input type="text" class="form-control" name="line_name" value="${name}"></td>
    <td>
      <div class="input-group">
        <input type="number" step="0.01" class="form-control text-end" name="line_price" value="${(+price || 0).toFixed(2)}">
        <span class="input-group-text">PLN</span>
        <button type="button" class="btn btn-outline-danger btn-sm" data-action="remove-line">Usuń</button>
      </div>
    </td>`;
  tbody.appendChild(tr);
  recalcSchemaTotal();
}

function removeRow(btn) {
  const tr = btn.closest('tr');
  if (tr) {
    tr.remove();
  }
  recalcSchemaTotal(); // mamy ją teraz globalnie
}

function ensureTrashButtons(modalBody) {
  const rows = modalBody.querySelectorAll('#serviceLinesTableBody tr');
  rows.forEach((row) => {
    const lastTd = row.querySelector('td:last-child');
    if (!lastTd || !lastTd.querySelector('button')) {
      const td = lastTd || row.insertCell(-1);
      td.className = 'text-center';
      td.innerHTML = `<button type="button" class="btn btn-sm btn-outline-danger" data-action="removeRow">🗑️</button>`;
    }
  });
}
