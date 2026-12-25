async function openEditModal(equipmentId) {
  // reset i otwarcie
  schematCount = 0;
  openProductModal();

  const title = document.getElementById('productModalTitle');
  if (title) {
    title.textContent = 'Edytuj sprzęt';
  }

  document.getElementById('schematyContainer').innerHTML = '';

  // 1) fetch JSON’a
  const res = await fetch(`/equipment/${equipmentId}/json`);
  const data = await res.json();

  // 2) wypełnij nagłówki
  document.querySelector('[name="model_name"]').value = data.name;
  document.querySelector('[name="eq_type"]').value = data.eq_type || '';
  document.querySelector('[name="description"]').value = data.description || '';
  document.querySelector('[name="last_service"]').value = data.last_service || '';
  document.querySelector('[name="equipment_id"]').value = equipmentId;

  // 3) pogrupuj główny + jego filtry
  const groups = [];
  data.schematy.forEach((s) => {
    if (!/^WYMIANA FILTRA/i.test(s.name)) {
      // nowa główna grupa
      groups.push({
        id: s.id,
        name: s.name,
        interval: s.interval,
        price: s.price,
        next_date: s.next_date || '',
        children: [],
      });
    } else {
      const last = groups[groups.length - 1];
      if (last) {
        last.children.push({
          id: s.id,
          name: s.name,
          price: s.price,
          interval: s.interval,
        });
      }
    }
  });

  // 4) wstaw każdy fieldset
  groups.forEach((g) => addOneSchemat(g));
}
document.addEventListener('DOMContentLoaded', () => {
  const equipmentId = new URLSearchParams(window.location.search).get('edit_equipment');

  if (equipmentId && /^\d+$/.test(equipmentId)) {
    openEditModal(Number(equipmentId));
  }
});

function onIntervalChange(sel) {
  const tr = sel.closest('tr');
  const dateInp = tr.querySelector('.suggested-date');
  if (!dateInp) {
    return;
  }

  // pobierz bazę daty
  const last = document.querySelector('[name="last_service"]').value;
  const base = last ? new Date(last) : new Date();

  // dodaj wybrany interwał
  const m = parseInt(sel.value, 10);
  if (!isNaN(m)) {
    base.setMonth(base.getMonth() + m);
    // sformatuj YYYY-MM-DD
    const Y = base.getFullYear();
    const Mo = String(base.getMonth() + 1).padStart(2, '0');
    const D = String(base.getDate()).padStart(2, '0');
    dateInp.value = `${Y}-${Mo}-${D}`;
  }
}
