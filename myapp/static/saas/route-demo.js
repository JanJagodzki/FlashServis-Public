(() => {
  'use strict';
  const root = document.getElementById('route-demo');
  const find = (selector) => root.querySelector(selector);
  const all = (selector) => Array.from(root.querySelectorAll(selector));
  const stops = all('.stop');
  const sheets = all('.sheet');
  const legs = all('#track path');
  const strokes = all('.track-done');
  const marker = find('#traveller');
  const next = find('.next');
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const lengths = legs.map((path) => path.getTotalLength());
  const distances = [0];
  lengths.forEach((length) => distances.push(distances.at(-1) + length));
  const last = stops.length - 1;

  let current = 0;
  let position = 0;
  let playing = !motion.matches;
  let visible = false;
  let move = null;
  let frame = null;
  let wait = 0;
  let previousTime = null;

  function show(index, announce) {
    if (current === index) {
      return;
    }
    const direction = index > current ? 1 : -1;
    current = index;
    stops.forEach((stop, i) => {
      stop.setAttribute('aria-pressed', String(i === index));
      sheets[i].hidden = i !== index;
    });
    find('#current').textContent = index + 1;
    next.querySelector('span').textContent =
      index === last ? 'Pierwsza wizyta' : 'Następna wizyta';
    if (announce) {
      find('[role=status]').textContent = stops[index].getAttribute('aria-label');
    }
    if (!motion.matches) {
      const timing = { duration: 440, easing: 'cubic-bezier(.2,.8,.25,1)' };
      sheets[index].animate(
        [
          { opacity: 0, transform: `translateX(${direction * 14}px)` },
          { opacity: 1, transform: 'translateX(0)' },
        ],
        timing
      );
      stops[index]
        .querySelector('.number')
        .animate([{ scale: '.87' }, { scale: '1.16', offset: 0.5 }, { scale: '1' }], timing);
    }
  }

  function draw(distance, travelling) {
    position = distance;
    marker.setAttribute('visibility', travelling ? 'visible' : 'hidden');
    const leg = distance < distances[1] ? 0 : 1;
    if (travelling) {
      const point = legs[leg].getPointAtLength(distance - distances[leg]);
      marker.setAttribute('transform', `translate(${point.x} ${point.y})`);
    }
    // When stationary, keep the full itinerary readable behind the active stop.
    strokes.forEach((line, i) => {
      line.style.strokeDasharray = lengths[i];
      line.style.strokeDashoffset = travelling
        ? Math.min(lengths[i], Math.max(0, distances[i + 1] - distance))
        : 0;
    });
  }

  function startMove(index, automatic) {
    wait = 0;
    const target = distances[index];
    if (!automatic) {
      show(index, true);
    }
    strokes.forEach((line) => {
      line.style.animation = 'none';
    });
    if (motion.matches || Math.abs(target - position) < 1) {
      move = null;
      draw(target, false);
      show(index, false);
      if (automatic && index === last) {
        playing = false;
      }
      return;
    }
    move = {
      from: position,
      index,
      automatic,
      elapsed: 0,
      duration: automatic ? 1020 : 560 + Math.abs(target - position) * 0.46,
    };
  }

  function tick(now) {
    frame = null;
    const elapsed = previousTime === null ? 0 : Math.min(now - previousTime, 80);
    previousTime = now;
    if (!move) {
      wait += elapsed;
      if (wait >= 1350 && current < last) {
        startMove(current + 1, true);
      }
    } else {
      move.elapsed += elapsed;
      const t = Math.min(1, move.elapsed / move.duration);
      const smooth = t * t * (3 - 2 * t);
      const target = distances[move.index];
      draw(move.from + (target - move.from) * smooth, t < 1);
      if (t === 1) {
        show(move.index, false);
        move = null;
        if (current === last) {
          playing = false;
        }
      }
    }
    schedule();
  }

  function schedule() {
    // Don't run an animation loop in a background tab or below the fold.
    if (!visible || document.hidden || (!playing && !move) || (!playing && move?.automatic)) {
      if (frame !== null) {
        cancelAnimationFrame(frame);
      }
      previousTime = null;
      frame = null;
    } else if (frame === null) {
      frame = requestAnimationFrame(tick);
    }
  }

  function select(index) {
    startMove(index, false);
    playing = false;
    schedule();
  }
  stops.forEach((stop, i) => stop.addEventListener('click', () => select(i)));
  next.addEventListener('click', () => select((current + 1) % stops.length));
  function updateTasks(sheet) {
    const total = sheet.querySelectorAll('input').length;
    const done = sheet.querySelectorAll('input:checked').length;
    sheet.querySelector('.count').textContent = `${done} z ${total}`;
    sheet.querySelector('.meter div').style.width = `${(100 * done) / total}%`;
  }
  root.addEventListener('change', (event) => {
    const sheet = event.target.closest('.sheet');
    if (sheet) {
      select(current);
      updateTasks(sheet);
    }
  });
  // Keep the focused checklist available even during automatic playback.
  root.addEventListener('focusin', (event) => {
    if (event.target.matches('input') && playing) {
      select(current);
    }
  });
  window.addEventListener('pageshow', () => sheets.forEach(updateTasks));
  motion.addEventListener('change', () => {
    if (motion.matches) {
      select(current);
    }
  });
  document.addEventListener('visibilitychange', schedule);
  new IntersectionObserver(
    ([entry]) => {
      visible = entry.intersectionRatio >= 0.3;
      schedule();
    },
    { threshold: 0.3 }
  ).observe(root);
})();
