function filterTable() {
  const search = document.getElementById('clientSearchInput').value.toLowerCase();
  const dateFrom = document.getElementById('dateFromInput').value;
  const dateTo = document.getElementById('dateToInput').value;

  document.querySelectorAll('#clientsTable tbody tr').forEach((row) => {
    const txt = row.textContent.toLowerCase();
    /* dopasowanie tekstu */
    let match = txt.includes(search);

    /* dopasowanie daty */
    const cellDate = row.cells[7].textContent.trim();
    if (cellDate) {
      const d = new Date(cellDate);
      if (dateFrom && d < new Date(dateFrom)) {
        match = false;
      }
      if (dateTo && d > new Date(dateTo)) {
        match = false;
      }
    }
    row.style.display = match ? '' : 'none';
  });
}

['keyup', 'change'].forEach((evt) => {
  document.getElementById('clientSearchInput').addEventListener('keyup', filterTable);
  document.getElementById('dateFromInput').addEventListener('change', filterTable);
  document.getElementById('dateToInput').addEventListener('change', filterTable);
});
