let currentSchematy = [];
const MAIN_NAMES = [
  /* … */
];
const MANUAL_LABELS = {
  serwis_calkowity: 'Serwis całkowity',
  serwis_dolny: 'Serwis dolny',
  serwis_woda: 'Serwis zmiękczacza do wody',
};

function insertSchemat(type) {
  console.log('insertSchemat:', type);
  closeSchematList();
  addOneSchemat({
    name: MANUAL_LABELS[type],
    interval: 6,
    price: 0,
    next_date: '',
  });
  toggleServiceCols(true);
}
function isFilter(name) {
  return /^wymiana filtra/i.test(name.trim());
}
function useTemplate(id) {
  const t = templates.find((x) => x.id == id);
  closeModal(); // zamknij katalog
  openProductModal(); // otwórz formularz

  document.querySelector('[name="model_name"]').value = t.name;
  document.querySelector('[name="eq_type"]').value = t.eq_type || '';

  t.descs.forEach(addOneSchemat);
}

function filterRow(name, interval = 6, price = 0, nextDate = '', withPlan = true) {
  const opts = Array.from({ length: 36 }, (_, i) => {
    const v = i + 1;
    return `<option value="${v}"${v === interval ? ' selected' : ''}>${v}</option>`;
  }).join('');

  return `
    <tr data-main="1">
      <td><input name="schemat_name[]" value="${name}" readonly data-look="full-width"></td>
      <td>
        <select name="schemat_interval[]" data-look="full-width" data-action="onIntervalChange">
          ${opts}
        </select>
      </td>
      <td><input name="schemat_price[]" type="number" step="0.01" value="${(+price).toFixed(2)}" data-look="full-width"></td>
      ${
        withPlan
          ? `<td class="plan-col text-center">
               <input type="checkbox" name="plan_service[]" data-action="toggleDateInput">
               <input type="hidden" name="plan_main_idx[]" value="" disabled>
               <br>
               <input type="date" name="suggested_date[]" class="suggested-date" data-look="min-width-115px" value="${nextDate}" disabled>
             </td>`
          : `<td class="plan-col"></td>`
      }
    </tr>`;
}
function priceOnlyRow(name, price = 0, interval = '', nextDate = '') {
  return `
    <tr>
      <td><input name="schemat_name[]" value="${name}" readonly data-look="full-width"></td>
      <td class="interval-col">
        <input type="hidden" name="schemat_interval[]" value="${interval}">
      </td>
      <td><input name="schemat_price[]" type="number" step="0.01" value="${(+price).toFixed(2)}" data-look="full-width"></td>
      <td class="plan-col"></td>
    </tr>`;
}

function extraRowsTemplate() {
  return `
    <tr>
      <td><input name="schemat_name[]" value="WYMIANA FILTRA DOLNEGO" readonly data-look="full-width"></td>
      <td></td>
      <td><input name="schemat_price[]" type="number" step="0.01" value="0.00" data-look="full-width"></td>
      <td class="plan-col"></td>
    </tr>
    <tr>
      <td><input name="schemat_name[]" value="WYMIANA FILTRA GÓRNEGO" readonly data-look="full-width"></td>
      <td></td>
      <td><input name="schemat_price[]" type="number" step="0.01" value="0.00" data-look="full-width"></td>
      <td class="plan-col"></td>
    </tr>`;
}

function extraRowTemplate() {
  return `
    <tr>
      <td><input name="schemat_name[]" value="WYMIANA FILTRA DOLNEGO" readonly data-look="full-width"></td>
      <td></td>
      <td><input name="schemat_price[]" type="number" step="0.01" value="0.00" data-look="full-width"></td>
      <td class="plan-col"></td>
    </tr>`;
}
