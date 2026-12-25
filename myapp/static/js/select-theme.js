(() => {
  'use strict';
  const entries = new WeakMap();
  let opened = null,
    sequence = 0;
  const normalize = (value) =>
    String(value)
      .toLocaleLowerCase('pl')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/ł/g, 'l');
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined) {
      node.textContent = text;
    }
    return node;
  };
  function label(select) {
    return (
      select.getAttribute('aria-label') ||
      Array.from(select.labels || [])
        .map((item) => item.textContent.trim())
        .join(' ') ||
      select.name ||
      'Wybierz opcję'
    );
  }
  function sync(entry) {
    const { select, button, text } = entry;
    const value = select.selectedOptions[0]?.textContent.trim() || 'Wybierz…';
    if (text.textContent !== value) {
      text.textContent = value;
    }
    button.disabled = select.disabled;
    const accessibleName = label(select) + ': ' + value;
    if (button.getAttribute('aria-label') !== accessibleName) {
      button.setAttribute('aria-label', accessibleName);
    }
    button.setAttribute('aria-required', String(select.required));
    if (opened?.entry === entry && select.disabled) {
      close();
    }
  }
  function close(returnFocus = false) {
    if (!opened) {
      return;
    }
    const { entry, panel } = opened;
    opened = null;
    entry.button.setAttribute('aria-expanded', 'false');
    entry.button.removeAttribute('aria-controls');
    panel.remove();
    if (returnFocus && entry.button.isConnected) {
      entry.button.focus();
    }
  }
  function position() {
    if (!opened) {
      return;
    }
    const { entry, panel } = opened;
    if (!entry.select.isConnected || !entry.button.getClientRects().length) {
      close();
      return;
    }
    const rect = entry.button.getBoundingClientRect();
    const width = Math.min(Math.max(rect.width, 250), window.innerWidth - 24);
    panel.style.width = width + 'px';
    panel.style.left =
      Math.max(12, Math.min(rect.left, window.innerWidth - width - 12)) + 'px';
    const below = window.innerHeight - rect.bottom - 12;
    const above = rect.top - 12;
    const upwards = below < 230 && above > below;
    panel.style.maxHeight = Math.max(100, Math.min(350, upwards ? above : below)) + 'px';
    panel.style.top = upwards ? 'auto' : rect.bottom + 6 + 'px';
    panel.style.bottom = upwards ? window.innerHeight - rect.top + 6 + 'px' : 'auto';
  }
  function choose(entry, index) {
    const option = entry.select.options[index];
    if (!option || option.disabled || option.parentElement.disabled) {
      return;
    }
    const changed = entry.select.selectedIndex !== index;
    entry.select.selectedIndex = index;
    entry.button.classList.remove('fs-select-invalid');
    sync(entry);
    close(true);
    if (changed) {
      entry.select.dispatchEvent(new Event('input', { bubbles: true }));
      entry.select.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }
  function render() {
    if (!opened) {
      return;
    }
    const { entry, list, search } = opened;
    list.replaceChildren();
    const query = normalize(search.value);
    let group = null;
    Array.from(entry.select.options).forEach((option, index) => {
      if (option.hidden || !normalize(option.textContent).includes(query)) {
        return;
      }
      const parent = option.parentElement;
      if (parent.tagName === 'OPTGROUP' && parent !== group) {
        list.append(element('div', 'fs-choice-group', parent.label));
        group = parent;
      }
      const row = element('button', 'fs-choice-option', option.textContent.trim());
      row.type = 'button';
      row.tabIndex = -1;
      row.setAttribute('role', 'option');
      row.setAttribute('aria-selected', String(option.selected));
      row.disabled = option.disabled || !!parent.disabled;
      row.onclick = () => choose(entry, index);
      list.append(row);
    });
    if (!list.children.length) {
      const empty = element('div', 'fs-choice-empty', 'Brak wyników');
      empty.setAttribute('role', 'status');
      list.append(empty);
    }
  }
  function open(entry, typed = '') {
    if (entry.select.disabled) {
      return;
    }
    if (opened?.entry === entry) {
      close(true);
      return;
    }
    close();
    sync(entry);
    const panel = element('div', 'fs-choice-panel');
    const search = element('input', 'fs-choice-search');
    search.type = 'search';
    search.placeholder = 'Szukaj…';
    search.setAttribute('aria-label', 'Szukaj: ' + label(entry.select));
    search.autocomplete = 'off';
    search.value = typed;
    search.hidden = entry.select.options.length < 8 && !typed;
    const list = element('div', 'fs-choice-list');
    list.id = 'fs-choice-list-' + ++sequence;
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', label(entry.select));
    panel.append(search, list);
    (entry.select.closest('dialog,.modal') || document.body).append(panel);
    opened = { entry, panel, search, list };
    entry.button.setAttribute('aria-expanded', 'true');
    entry.button.setAttribute('aria-controls', list.id);
    search.addEventListener('input', render);
    panel.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        close(true);
        return;
      }
      if (event.key === 'Tab') {
        close();
        return;
      }
      if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
        return;
      }
      if ((event.key === 'Home' || event.key === 'End') && event.target === search) {
        return;
      }
      event.preventDefault();
      const rows = Array.from(list.querySelectorAll('button:not(:disabled)'));
      const index = rows.indexOf(document.activeElement);
      const next =
        event.key === 'Home'
          ? 0
          : event.key === 'End'
            ? rows.length - 1
            : (index + (event.key === 'ArrowUp' ? -1 : 1) + rows.length) % rows.length;
      rows[next]?.focus();
    });
    render();
    position();
    if (!search.hidden) {
      search.focus();
    } else {
      (
        list.querySelector('[aria-selected="true"]:not(:disabled)') ||
        list.querySelector('button:not(:disabled)')
      )?.focus();
    }
  }
  function enhance(select) {
    if (
      entries.has(select) ||
      select.multiple ||
      select.size > 1 ||
      select.dataset.nativeSelect !== undefined ||
      select.hidden
    ) {
      return;
    }
    const wrapper = element('span', 'fs-select');
    const button = element('button', 'fs-select-trigger');
    const text = element('span', 'fs-select-text');
    button.type = 'button';
    button.setAttribute('aria-haspopup', 'listbox');
    button.setAttribute('aria-expanded', 'false');
    button.append(text);
    select.before(wrapper);
    wrapper.append(select, button);
    select.classList.add('fs-select-native');
    select.tabIndex = -1;
    select.setAttribute('aria-hidden', 'true');
    const entry = { select, wrapper, button, text };
    entries.set(select, entry);
    button.addEventListener('click', () => open(entry));
    button.addEventListener('keydown', (event) => {
      if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
        event.preventDefault();
        open(entry);
      } else if (
        event.key.length === 1 &&
        event.key !== ' ' &&
        !event.ctrlKey &&
        !event.altKey &&
        !event.metaKey
      ) {
        event.preventDefault();
        open(entry, event.key);
      }
    });
    select.addEventListener('focus', () => button.focus());
    select.addEventListener('invalid', () => {
      button.classList.add('fs-select-invalid');
      button.focus();
    });
    select.addEventListener('change', () => {
      sync(entry);
      if (opened?.entry === entry) {
        render();
      }
    });
    select.form?.addEventListener('reset', () => setTimeout(() => sync(entry), 0));
    new MutationObserver(() => {
      sync(entry);
      if (opened?.entry === entry) {
        render();
        position();
      }
    }).observe(select, {
      subtree: true,
      childList: true,
      characterData: true,
      attributes: true,
      attributeFilter: ['disabled', 'selected', 'label', 'required', 'hidden'],
    });
    sync(entry);
  }
  function scan(root) {
    if (root.nodeType !== 1 && root !== document) {
      return;
    }
    if (root.matches?.('select')) {
      enhance(root);
    }
    root.querySelectorAll?.('select').forEach(enhance);
  }
  function start() {
    scan(document);
    new MutationObserver((records) => {
      for (const record of records) for (const node of record.addedNodes) scan(node);
      // Existing modal code can set .value directly while replacing its content.
      document.querySelectorAll('select').forEach((select) => {
        const entry = entries.get(select);
        if (entry) {
          sync(entry);
        }
      });
      if (opened && !opened.entry.select.isConnected) {
        close();
      }
    }).observe(document.body, { childList: true, subtree: true });
  }
  document.addEventListener('pointerdown', (event) => {
    if (
      opened &&
      !opened.panel.contains(event.target) &&
      !opened.entry.wrapper.contains(event.target)
    ) {
      close();
    }
  });
  document.addEventListener('focusin', (event) => {
    if (
      opened &&
      !opened.panel.contains(event.target) &&
      !opened.entry.wrapper.contains(event.target)
    ) {
      close();
    }
  });
  window.addEventListener('resize', position);
  document.addEventListener(
    'scroll',
    (event) => {
      if (opened && !opened.panel.contains(event.target)) {
        position();
      }
    },
    true
  );
  document.addEventListener('change', (event) => {
    const entry = entries.get(event.target);
    if (entry) {
      sync(entry);
    }
  });
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
