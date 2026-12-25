window.currentEqId = null;
function fmtDate(d) {
  if (!d) {
    return '';
  }
  return String(d).split('T')[0];
}
function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

// Delegacja kliknięcia na przycisk „Historia”
document.addEventListener('click', function (e) {
  const btn = e.target.closest('.btn-history');
  if (!btn) {
    return;
  }
  openHistoryModal(btn.dataset.eqid, btn.dataset.eqname);
});

// Listener-y po załadowaniu DOM (żeby elementy na pewno już były)
document.addEventListener('DOMContentLoaded', function () {
  const addBtn = document.getElementById('hist-add-row');
  const saveBtn = document.getElementById('hist-save-new');
  if (addBtn) {
    addBtn.addEventListener('click', addEmptyHistoryRow);
  }
  if (saveBtn) {
    saveBtn.addEventListener('click', saveNewHistoryRows);
  }
});

function openHistoryModal(eqId, eqName) {
  window.currentEqId = eqId;
  document.getElementById('histTitle').textContent = eqName || '';
  const tbody = document.getElementById('histBody');
  tbody.innerHTML = '<tr><td colspan="5" class="text-center">Ładowanie…</td></tr>';
  document.getElementById('historyModal').style.display = 'block';

  fetch(`/equipment/${eqId}/history_json`)
    .then((resp) => resp.json())
    .then((json) => renderHistoryRows(json.items || []))
    .catch(() => {
      tbody.innerHTML =
        '<tr><td colspan="5" class="text-danger text-center">Błąd ładowania</td></tr>';
    });
}

function closeHistoryModal() {
  document.getElementById('historyModal').style.display = 'none';
}
function fmtMoneyPL(val) {
  const n = Number(val || 0);
  return new Intl.NumberFormat('pl-PL', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n);
}

function renderHistoryRows(items) {
  const tbody = document.getElementById('histBody');
  tbody.innerHTML = '';
  if (!items.length) {
    tbody.innerHTML =
      '<tr><td colspan="6" class="text-center text-muted">Brak wpisów</td></tr>';
    return;
  }
  items.forEach((it, idx) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td class="text-center">${idx + 1}.</td>
      <td class="text-center">${fmtDate(it.date)}</td>
      <td>${escapeHtml(it.name || '')}</td>
      <td class="text-center">${it.visit ? '✅' : '<span data-look="color-e74c3c">●</span>'}</td>
      <td class="text-end">${fmtMoneyPL(it.cost ?? it.price)}</td>
      <td>${escapeHtml(it.notes || '')}</td>`;
    tbody.appendChild(tr);
  });
}

// ➕ Dodaj pusty wiersz do wpisania (teraz z datą)
function addEmptyHistoryRow() {
  const tbody = document.getElementById('histBody');
  const tr = document.createElement('tr');
  tr.className = 'hist-new';
  tr.innerHTML = `
    <td class="text-center">+</td>
    <td><input type="date" class="form-control form-control-sm" value="${todayISO()}"></td>
    <td><input class="form-control form-control-sm" placeholder="Nazwa (np. Serwis dolny)"></td>
    <td class="text-center"><input type="checkbox" class="form-check-input form-check-input-sm" title="Umówiona?"></td>
    <td><input type="number" step="0.01" class="form-control form-control-sm text-end" placeholder="Koszt usługi" value="0.00"></td>
    <td><input class="form-control form-control-sm" placeholder="Uwagi"></td>`;
  // nowy wiersz na górze
  tbody.prepend(tr);
}

// 💾 Zapis nowych wierszy (wysyłamy też datę)
async function saveNewHistoryRows() {
  const rows = Array.from(document.querySelectorAll('#histBody tr.hist-new'));
  if (!rows.length) {
    return closeHistoryModal();
  }

  for (const r of rows) {
    const date = r.querySelector('input[type="date"]').value || todayISO();
    const name = r.querySelector('input[placeholder^="Nazwa"]').value.trim();
    const visit = r.querySelector('input[type="checkbox"]').checked;
    const price = parseFloat(r.querySelector('input[type="number"]').value || 0) || 0;
    const notes = r.querySelector('input[placeholder="Uwagi"]').value.trim();
    if (!name) {
      continue;
    }

    await fetch(`/equipment/${window.currentEqId}/history_add`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ date, name, visit, price, notes }),
    });
  }
  // odśwież dane po zapisie
  openHistoryModal(window.currentEqId, document.getElementById('histTitle').textContent);
}
// helper
function escapeHtml(s) {
  return (s || '').replace(
    /[&<>"']/g,
    (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m]
  );
}
let schematCount = 0;
