// The same release manifest is used by installed Android clients.
async function showAndroidDownload() {
  if (location.protocol !== 'https:') {
    return;
  }
  const box = document.querySelector('.app-install');
  try {
    const response = await fetch('/mobile-updates/current.json', {
      cache: 'no-cache',
      redirect: 'error',
    });
    if (!response.ok) {
      return;
    }
    const release = await response.json();
    if (release.packageName !== 'pl.flashserwis.mobile' || release.schema !== 1) {
      return;
    }
    if (
      !/^\d+\.\d+\.\d+$/.test(release.versionName) ||
      !Number.isSafeInteger(release.versionCode)
    ) {
      return;
    }

    const path =
      '/mobile-updates/Flashserwis-' +
      release.versionName +
      '-' +
      release.versionCode +
      '.apk';
    const file = new URL(release.apkUrl, location.origin);
    if (file.href !== location.origin + path || file.protocol !== 'https:') {
      return;
    }
    box.querySelector('a').href = path;
    box.querySelector('small').textContent = 'Plik APK · wersja ' + release.versionName;
    box.hidden = false;
  } catch {
    // The local demo and other installations may not host Android releases.
  }
}

function setupGallery() {
  const viewer = document.querySelector('.app-viewer');
  if (!viewer.showModal) {
    return;
  }

  const links = Array.from(document.querySelectorAll('.app-gallery a'));
  const titles = ['Panel klientów', 'Wizyta z kodu QR', 'Zdjęcia i komentarze'];
  const picture = viewer.querySelector('img');
  let current = 0;

  function show(index) {
    current = (index + links.length) % links.length;
    picture.src = links[current].href;
    picture.alt = titles[current];
    viewer.querySelector('[aria-live]').textContent = titles[current];
  }
  links.forEach((link, index) => {
    link.addEventListener('click', (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) {
        return;
      }
      event.preventDefault();
      show(index === 2 ? 1 : index);
      viewer.showModal();
    });
  });
  viewer.querySelector('.viewer-prev').onclick = () => show(current - 1);
  viewer.querySelector('.viewer-next').onclick = () => show(current + 1);
  viewer.querySelector('.viewer-close').onclick = () => viewer.close();
  viewer.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowLeft') {
      show(current - 1);
    }
    if (event.key === 'ArrowRight') {
      show(current + 1);
    }
  });
  viewer.addEventListener('click', (event) => {
    if (event.target === viewer) {
      viewer.close();
    }
  });
}

setupGallery();
showAndroidDownload();
