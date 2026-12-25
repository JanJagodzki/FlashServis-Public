(() => {
  const canvas = document.querySelector('.hero-network');
  const ctx = canvas?.getContext('2d');
  if (!ctx) {
    return;
  }

  const hero = canvas.closest('.hero');
  const preview = canvas.parentElement;
  const copy = hero.querySelector('.copy');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = { x: 0, y: 0, active: false, strength: 0 };
  const points = [];
  let width, height, reach, text, mapLeft, mapTop;
  let visible = false;
  let frame = 0;
  let lastTime = 0;
  let time = 0;

  function resize() {
    const bounds = hero.getBoundingClientRect();
    const map = preview.getBoundingClientRect();
    mapLeft = map.left - bounds.left;
    mapTop = map.top - bounds.top;
    width = bounds.width;
    height = bounds.height;
    // Keep the canvas between the city and the route, but cover the full hero.
    canvas.style.left = -mapLeft + 'px';
    canvas.style.top = -mapTop + 'px';
    canvas.style.width = width + 'px';
    canvas.style.height = height + 'px';
    const scale = Math.min(window.devicePixelRatio, 2);
    canvas.width = width * scale;
    canvas.height = height * scale;
    ctx.scale(scale, scale);
    ctx.fillStyle = ctx.strokeStyle = getComputedStyle(canvas).color;

    const padding = getComputedStyle(copy);
    text = {
      left: copy.offsetLeft,
      top: copy.offsetTop + parseFloat(padding.paddingTop),
      right: copy.offsetLeft + copy.offsetWidth,
      bottom: copy.offsetTop + copy.offsetHeight - parseFloat(padding.paddingBottom),
    };
    // One anchor per cell keeps small screens covered without dense clusters.
    const spacing = Math.max(width < 811 ? 64 : 82, Math.sqrt((width * height) / 165));
    const columns = Math.max(1, Math.round(width / spacing));
    const rows = Math.max(1, Math.round(height / spacing));
    const count = columns * rows;
    reach = spacing * 1.78;
    while (points.length < count) {
      points.push({
        jitterX: Math.random(),
        jitterY: Math.random(),
        phase: Math.random() * Math.PI * 2,
        speed: 0.1 + Math.random() * 0.14,
        radius: 1.25 + Math.random() * 1.45,
      });
    }
    points.length = count;
    points.forEach((point, i) => {
      point.u = ((i % columns) + point.jitterX) / columns;
      point.v = (Math.floor(i / columns) + point.jitterY) / rows;
    });
    pointer.active = false;
    pointer.strength = 0;
    draw();
  }

  function update(point) {
    const angle = point.phase + time * point.speed;
    point.x = point.u * width + Math.cos(angle) * 31;
    point.y = point.v * height + Math.sin(angle * 1.3) * 24;
    const dx = pointer.x - point.x;
    const dy = pointer.y - point.y;
    const pull = Math.max(0, 1 - Math.hypot(dx, dy) / (reach * 1.4)) * pointer.strength;
    point.x += dx * pull * 0.5;
    point.y += dy * pull * 0.5;

    // Fade into the margins of the text and keep the route in the foreground.
    const distance = Math.max(
      text.left - point.x,
      point.x - text.right,
      text.top - point.y,
      point.y - text.bottom,
      0
    );
    const onMap = point.x > mapLeft && point.y > mapTop;
    point.alpha = Math.min(1, distance / (width < 811 ? 30 : 52)) * (onMap ? 0.68 : 1);
  }

  function link(a, b, opacity) {
    if (!opacity || Math.abs(a.x - b.x) >= reach || Math.abs(a.y - b.y) >= reach) {
      return;
    }
    const distance = Math.hypot(a.x - b.x, a.y - b.y);
    if (distance >= reach) {
      return;
    }
    ctx.globalAlpha = opacity * (1 - distance / reach);
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  function draw() {
    if (!width || !height) {
      return;
    }
    ctx.clearRect(0, 0, width, height);
    points.forEach(update);
    points.forEach((point, i) => {
      if (!point.alpha) {
        return;
      }
      for (let j = 0; j < i; j++) {
        const other = points[j];
        link(point, other, 0.39 * Math.min(point.alpha, other.alpha));
      }
      if (pointer.strength) {
        link(point, pointer, 0.65 * pointer.strength * point.alpha);
      }
      ctx.globalAlpha = 0.6 * point.alpha;
      ctx.beginPath();
      ctx.arc(point.x, point.y, point.radius, 0, Math.PI * 2);
      ctx.fill();
      if (point.radius > 2.4) {
        ctx.globalAlpha = 0.1 * point.alpha;
        ctx.beginPath();
        ctx.arc(point.x, point.y, 6, 0, Math.PI * 2);
        ctx.fill();
      }
    });
  }

  function animate(now) {
    frame = requestAnimationFrame(animate);
    if (now - lastTime < 1000 / 30 - 1) {
      return;
    }
    time += Math.min(now - lastTime, 60) / 1000;
    lastTime = now;
    pointer.strength += (Number(pointer.active) - pointer.strength) * 0.2;
    draw();
  }

  function checkMotion() {
    cancelAnimationFrame(frame);
    if (visible && !document.hidden && !reduce.matches) {
      frame = requestAnimationFrame(animate);
    } else {
      pointer.active = false;
      pointer.strength = 0;
      draw();
    }
  }

  hero.addEventListener('pointermove', (event) => {
    if (event.pointerType === 'touch' || reduce.matches) {
      return;
    }
    const bounds = hero.getBoundingClientRect();
    pointer.x = event.clientX - bounds.left;
    pointer.y = event.clientY - bounds.top;
    pointer.active = true;
  });
  hero.addEventListener('pointerleave', () => {
    pointer.active = false;
  });
  hero.addEventListener('pointercancel', () => {
    pointer.active = false;
  });
  document.addEventListener('visibilitychange', checkMotion);
  reduce.addEventListener('change', checkMotion);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    checkMotion();
  }).observe(hero);
  const observer = new ResizeObserver(resize);
  observer.observe(hero);
  observer.observe(copy);
})();
