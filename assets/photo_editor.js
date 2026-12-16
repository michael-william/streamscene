/* Photo editor for picture posts: whole photo or fill the frame, drag, zoom, turn.
   Everything happens in the browser; the server receives one upright image.
   Opened by the #picture-upload-input file field and by ssAdjustPhoto(url). */
(function () {
  if (window.ssAdjustPhoto) return;

  // The photo area on the frame, in frame pixels (core/image_renderer.py:
  // 480 - PADDING wide, 480 - TOP_BAR_HEIGHT - 2 * PADDING high)
  const W = 440, H = 340;
  const WORK_MAX = 2000;      // longest side kept while editing, so dragging stays smooth
  const WHOLE_MAX = 1600;     // longest side of an uploaded whole photo
  const FILL_SCALE = 3;       // a filled photo is uploaded at 1320 x 1020
  const ZOOM_MAX = 4;
  const SERVER_LIMIT = 5000000;

  let edit = null;            // { file, image, width, height, turns, fill, zoom, x, y }
  let ui = null;
  const pointers = new Map();

  function build() {
    const dialog = document.createElement('dialog');
    dialog.className = 'ss-photo';
    dialog.setAttribute('aria-labelledby', 'ss-photo-title');
    dialog.innerHTML = `
      <h2 id="ss-photo-title" class="ss-h2">Fit your photo</h2>
      <canvas tabindex="0" role="img"></canvas>
      <p class="ss-photo-hint"></p>
      <div class="ss-segments" role="group" aria-label="How the photo fits">
        <button type="button" class="ss-segment" data-fit="whole">Whole photo</button>
        <button type="button" class="ss-segment" data-fit="fill">Fill the frame</button>
      </div>
      <div class="ss-photo-tools">
        <label>Zoom <input type="range" min="1" max="${ZOOM_MAX}" step="0.01"></label>
        <button type="button" class="ss-photo-button" data-do="turn">Rotate</button>
      </div>
      <p class="ss-photo-error" role="alert" hidden></p>
      <div class="ss-photo-actions">
        <button type="button" class="ss-photo-button" data-do="cancel">Cancel</button>
        <button type="button" class="ss-photo-button ss-photo-use" data-do="use">Use photo</button>
      </div>`;
    document.body.appendChild(dialog);

    const find = (selector) => dialog.querySelector(selector);
    ui = {
      dialog, canvas: find('canvas'), hint: find('.ss-photo-hint'), zoom: find('input'),
      error: find('.ss-photo-error'), use: find('[data-do=use]'),
      fits: [...dialog.querySelectorAll('[data-fit]')], busy: false,
    };

    ui.fits.forEach((button) => button.addEventListener('click', () => {
      edit.fill = button.dataset.fit === 'fill';
      draw();
    }));
    ui.zoom.addEventListener('input', () => zoomTo(Number(ui.zoom.value)));
    find('[data-do=turn]').addEventListener('click', () => {
      edit.turns = (edit.turns + 1) % 4;
      [edit.x, edit.y] = [-edit.y, edit.x];
      draw();
    });
    find('[data-do=cancel]').addEventListener('click', () => dialog.close());
    ui.use.addEventListener('click', use);
    dialog.addEventListener('cancel', (event) => { if (ui.busy) event.preventDefault(); });
    dialog.addEventListener('close', () => pointers.clear());

    const canvas = ui.canvas;
    canvas.addEventListener('pointerdown', (event) => {
      canvas.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, [event.clientX, event.clientY]);
    });
    canvas.addEventListener('pointermove', move);
    ['pointerup', 'pointercancel'].forEach((name) =>
      canvas.addEventListener(name, (event) => pointers.delete(event.pointerId)));
    canvas.addEventListener('wheel', (event) => {
      if (!edit.fill) return;
      event.preventDefault();
      zoomTo(edit.zoom * Math.exp(-event.deltaY / 500));
    }, { passive: false });
    canvas.addEventListener('keydown', (event) => {
      const step = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] }[event.key];
      if (!step || !edit.fill) return;
      event.preventDefault();
      pan(step[0], step[1]);
    });
  }

  function move(event) {
    const before = pointers.get(event.pointerId);
    if (!before || !edit.fill || ui.busy) return;
    const others = [...pointers].filter(([id]) => id !== event.pointerId).map(([, point]) => point);
    const now = [event.clientX, event.clientY];
    pointers.set(event.pointerId, now);
    const toFrame = W / ui.canvas.clientWidth;
    const share = toFrame / pointers.size;   // two fingers moving together pan once, not twice
    edit.x += (now[0] - before[0]) * share;
    edit.y += (now[1] - before[1]) * share;
    if (others.length) {
      const gap = (a, b) => Math.max(20, Math.hypot(a[0] - b[0], a[1] - b[1]));
      zoomTo(edit.zoom * gap(now, others[0]) / gap(before, others[0]));
    } else {
      draw();
    }
  }

  function pan(dx, dy) { edit.x += dx; edit.y += dy; draw(); }

  function zoomTo(zoom) {
    const next = Math.min(ZOOM_MAX, Math.max(1, zoom));
    edit.x *= next / edit.zoom;   // keep the middle of the view in place
    edit.y *= next / edit.zoom;
    edit.zoom = next;
    draw();
  }

  function turnedSize() {
    return edit.turns % 2 ? [edit.height, edit.width] : [edit.width, edit.height];
  }

  // Draws the photo centred on (x, y) in a canvas context
  function paint(context, x, y, scale) {
    context.save();
    context.translate(x, y);
    context.rotate(edit.turns * Math.PI / 2);
    context.scale(scale, scale);
    context.imageSmoothingQuality = 'high';
    context.drawImage(edit.image, -edit.width / 2, -edit.height / 2);
    context.restore();
  }

  function fillScale() {
    const [width, height] = turnedSize();
    const scale = Math.max(W / width, H / height) * edit.zoom;
    // Never let the photo's edge come inside the frame
    const limit = (value, room) => Math.min(room, Math.max(-room, value));
    edit.x = limit(edit.x, Math.max(0, (width * scale - W) / 2));
    edit.y = limit(edit.y, Math.max(0, (height * scale - H) / 2));
    return scale;
  }

  function draw() {
    const canvas = ui.canvas;
    const density = Math.min(3, window.devicePixelRatio || 1);
    canvas.width = W * density;
    canvas.height = H * density;
    const context = canvas.getContext('2d');
    context.scale(density, density);
    const [width, height] = turnedSize();
    if (edit.fill) {
      const scale = fillScale();
      paint(context, W / 2 + edit.x, H / 2 + edit.y, scale);
    } else {
      paint(context, W / 2, H / 2, Math.min(W / width, H / height));
    }
    canvas.style.cursor = edit.fill ? 'grab' : 'default';
    canvas.style.touchAction = edit.fill ? 'none' : 'auto';
    canvas.setAttribute('aria-label', edit.fill
      ? 'Your photo, filling the frame. Arrow keys move it.' : 'Your whole photo');
    ui.hint.textContent = edit.fill
      ? 'Drag the photo to choose what shows.' : 'Nothing is cut off.';
    ui.fits.forEach((button) =>
      button.setAttribute('aria-pressed', String((button.dataset.fit === 'fill') === edit.fill)));
    ui.zoom.disabled = !edit.fill;
    ui.zoom.value = edit.zoom;
  }

  function showError(text) {
    ui.error.textContent = text;
    ui.error.hidden = !text;
  }

  async function result() {
    const untouched = !edit.fill && !edit.turns;
    // Keeps transparency, which a JPEG would lose
    if (untouched && edit.file.type !== 'image/jpeg' && edit.file.size <= SERVER_LIMIT) return edit.file;

    const canvas = document.createElement('canvas');
    const [width, height] = turnedSize();
    const scale = edit.fill ? FILL_SCALE : Math.min(1, WHOLE_MAX / Math.max(width, height));
    canvas.width = Math.round((edit.fill ? W : width) * scale);
    canvas.height = Math.round((edit.fill ? H : height) * scale);
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    if (edit.fill) {
      const photoScale = fillScale() * scale;
      paint(context, canvas.width / 2 + edit.x * scale, canvas.height / 2 + edit.y * scale, photoScale);
    } else {
      paint(context, canvas.width / 2, canvas.height / 2, scale);
    }
    const blob = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.9));
    if (!blob) throw new Error('the photo could not be prepared');
    return new File([blob], 'photo.jpg', { type: 'image/jpeg' });
  }

  // Hands a value to a Reflex input, which only listens to native input events
  function setInput(id, value) {
    const input = document.getElementById(id);
    if (!input) throw new Error('the post form is no longer open');
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }

  async function use() {
    if (ui.busy) return;
    ui.busy = true;
    const controls = [...ui.dialog.querySelectorAll('button, input')];
    controls.forEach((control) => { control.disabled = true; });
    ui.use.textContent = 'Uploading…';
    showError('');
    try {
      const body = new FormData();
      body.append('file', await result());
      const response = await fetch('/api/custom-upload', { method: 'POST', body });
      const data = await response.json().catch(() => ({}));
      if (!data.success) throw new Error(data.error || data.detail || `server error ${response.status}`);
      edit.url = data.url;
      setInput('js-uploaded-filename', data.filename);
      await new Promise((done) => setTimeout(done, 50));   // the URL triggers the sync, so it goes last
      setInput('js-uploaded-url', data.url);
      ui.dialog.close();
    } catch (error) {
      console.error('[PHOTO]', error);
      showError(`Upload failed: ${error.message}. Please try again.`);
    } finally {
      ui.busy = false;
      ui.use.textContent = 'Use photo';
      controls.forEach((control) => { control.disabled = false; });
      draw();
    }
  }

  // Browsers apply the EXIF rotation tag when drawing an <img>, so this copy is upright
  async function load(file) {
    const url = URL.createObjectURL(file);
    try {
      const photo = new Image();
      photo.src = url;
      await photo.decode();
      const scale = Math.min(1, WORK_MAX / Math.max(photo.naturalWidth, photo.naturalHeight));
      const image = document.createElement('canvas');
      image.width = Math.max(1, Math.round(photo.naturalWidth * scale));
      image.height = Math.max(1, Math.round(photo.naturalHeight * scale));
      const context = image.getContext('2d');
      context.imageSmoothingQuality = 'high';
      context.drawImage(photo, 0, 0, image.width, image.height);
      return { file, image, width: image.width, height: image.height, turns: 0, fill: false, zoom: 1, x: 0, y: 0 };
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function open() {
    if (!ui) build();
    showError('');
    draw();
    ui.dialog.showModal();
  }

  function formError(text) {
    const box = document.getElementById('picture-error-message');
    if (!box) return;
    box.textContent = text;
    box.style.display = text ? 'block' : 'none';
  }

  // Listening on the document keeps working when Reflex redraws the form
  document.addEventListener('change', async (event) => {
    if (event.target.id !== 'picture-upload-input') return;
    const file = event.target.files[0];
    event.target.value = '';   // so the same photo can be picked again
    if (!file) return;
    formError('');
    try {
      edit = await load(file);
    } catch (error) {
      console.error('[PHOTO]', error);
      formError('This photo could not be opened. Please try a JPEG, PNG or WebP image.');
      return;
    }
    open();
  });

  // Reopens the last photo as it was left; after a page reload, the uploaded copy
  window.ssAdjustPhoto = async function (url) {
    if (!edit || edit.url !== url) {
      const response = await fetch(url);
      if (!response.ok) return;
      edit = await load(await response.blob());
      edit.url = url;
    }
    open();
  };
})();
