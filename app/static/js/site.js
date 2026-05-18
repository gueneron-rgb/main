const toggle = document.querySelector('[data-nav-toggle]');
const navigation = document.querySelector('[data-nav]');

if (toggle && navigation) {
  toggle.addEventListener('click', () => {
    navigation.classList.toggle('is-open');
  });
}

document.querySelectorAll('[data-tabs]').forEach((tabs) => {
  const buttons = tabs.querySelectorAll('[data-tab]');
  const panels = tabs.querySelectorAll('.tab-panel');

  buttons.forEach((button) => {
    button.addEventListener('click', () => {
      const target = button.getAttribute('data-tab');
      buttons.forEach((item) => item.classList.toggle('is-active', item === button));
      panels.forEach((panel) => panel.classList.toggle('is-active', panel.id === target));
    });
  });
});

document.querySelectorAll('[data-carousel]').forEach((carousel) => {
  const track = carousel.querySelector('[data-carousel-track]');
  const previous = carousel.querySelector('[data-carousel-prev]');
  const next = carousel.querySelector('[data-carousel-next]');

  if (!track || !previous || !next) return;

  const scrollCarousel = (direction) => {
    track.scrollBy({ left: direction * Math.max(240, track.clientWidth * 0.72), behavior: 'smooth' });
  };

  previous.addEventListener('click', () => scrollCarousel(-1));
  next.addEventListener('click', () => scrollCarousel(1));
});

document.querySelectorAll('[data-gallery-album]').forEach((album, albumIndex) => {
  const albumId = `album-${albumIndex}`;
  const mainImage = album.querySelector('[data-gallery-main]');
  const title = album.querySelector('[data-gallery-title]');
  const count = album.querySelector('[data-gallery-count]');
  const previous = album.querySelector('[data-gallery-prev]');
  const next = album.querySelector('[data-gallery-next]');
  const openLightbox = album.querySelector('[data-gallery-open]');
  const lightbox = document.querySelector('[data-gallery-lightbox]');
  const lightboxImage = lightbox?.querySelector('[data-lightbox-image]');
  const lightboxTitle = lightbox?.querySelector('[data-lightbox-title]');
  const lightboxCount = lightbox?.querySelector('[data-lightbox-count]');
  const lightboxPrevious = lightbox?.querySelector('[data-lightbox-prev]');
  const lightboxNext = lightbox?.querySelector('[data-lightbox-next]');
  const lightboxClose = lightbox?.querySelector('[data-gallery-close]');
  const images = Array.from(album.querySelectorAll('.gallery-album-image')).map((item) => ({
    src: item.dataset.src,
    title: item.dataset.title,
  }));

  if (!mainImage || !title || !count || images.length === 0) return;

  let currentIndex = 0;

  const showImage = (index) => {
    currentIndex = (index + images.length) % images.length;
    mainImage.src = images[currentIndex].src;
    mainImage.alt = images[currentIndex].title;
    title.textContent = images[currentIndex].title;
    count.textContent = `${currentIndex + 1} / ${images.length}`;
    updateLightbox();
  };

  const showLightboxImage = (index) => {
    showImage(index);
    updateLightbox();
  };

  function updateLightbox() {
    if (!lightbox?.open || lightbox.dataset.activeAlbum !== albumId || !lightboxImage || !lightboxTitle || !lightboxCount) return;
    lightboxImage.src = images[currentIndex].src;
    lightboxImage.alt = images[currentIndex].title;
    lightboxTitle.textContent = images[currentIndex].title;
    lightboxCount.textContent = `${currentIndex + 1} / ${images.length}`;
  };

  album.querySelectorAll('[data-gallery-image]').forEach((button) => {
    button.addEventListener('click', () => {
      const nextIndex = images.findIndex((image) => image.src === button.dataset.galleryImage);
      showImage(nextIndex >= 0 ? nextIndex : 0);
      album.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  });

  previous?.addEventListener('click', () => showImage(currentIndex - 1));
  next?.addEventListener('click', () => showImage(currentIndex + 1));
  openLightbox?.addEventListener('click', () => {
    if (!lightbox || !lightboxImage || !lightboxTitle || !lightboxCount) return;
    if (typeof lightbox.showModal === 'function') {
      lightbox.dataset.activeAlbum = albumId;
      lightbox.showModal();
      updateLightbox();
    }
  });
  lightboxPrevious?.addEventListener('click', () => {
    if (lightbox?.dataset.activeAlbum === albumId) showLightboxImage(currentIndex - 1);
  });
  lightboxNext?.addEventListener('click', () => {
    if (lightbox?.dataset.activeAlbum === albumId) showLightboxImage(currentIndex + 1);
  });
  lightboxClose?.addEventListener('click', () => lightbox?.close());
  showImage(0);
});

// Zoomable images — click to open in fullscreen lightbox
(function() {
  const dialog = document.querySelector('[data-zoom-lightbox]');
  if (!dialog) return;
  const image = dialog.querySelector('[data-zoom-image]');
  const closeBtn = dialog.querySelector('[data-zoom-close]');
  const open = (src, alt) => {
    image.src = src;
    image.alt = alt || '';
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
  };
  const close = () => {
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
    image.src = '';
  };
  document.querySelectorAll('img.zoomable').forEach((img) => {
    img.addEventListener('click', () => open(img.currentSrc || img.src, img.alt));
  });
  closeBtn.addEventListener('click', close);
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) close();
  });
  dialog.addEventListener('cancel', (event) => { event.preventDefault(); close(); });
})();
