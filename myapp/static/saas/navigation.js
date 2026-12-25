(() => {
  'use strict';

  const menu = document.querySelector('.menu');
  const nav = document.getElementById('links');
  function openMenu(open) {
    menu.setAttribute('aria-expanded', String(open));
    nav.classList.toggle('open', open);
  }
  menu.addEventListener('click', (event) => {
    const opening = !nav.classList.contains('open');
    openMenu(opening);
    if (opening && !event.detail) {
      nav.querySelector('a').focus();
    }
  });
  document.addEventListener('focusin', (event) => {
    if (!nav.contains(event.target) && event.target !== menu) {
      openMenu(false);
    }
  });
  document.addEventListener('click', (event) => {
    if (!menu.contains(event.target)) {
      openMenu(false);
    }
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && nav.classList.contains('open')) {
      openMenu(false);
      menu.focus();
    }
  });
})();
