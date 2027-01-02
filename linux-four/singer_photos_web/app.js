(() => {
  const MAX_DIM = 1920;
  const JPEG_QUALITY = 0.85;

  const state = {
    view: "camera",
    filter: "all",
    facingMode: "environment",
    stream: null,
    photos: [],
    uploading: false,
  };

  const els = {
    video: document.getElementById("video"),
    cameraFallback: document.getElementById("camera-fallback"),
    flash: document.getElementById("flash"),
    canvas: document.getElementById("capture-canvas"),
    shutterBtn: document.getElementById("shutter-btn"),
    flipBtn: document.getElementById("flip-btn"),
    fileInput: document.getElementById("file-input"),
    countPill: document.getElementById("count-pill"),
    selectedCount: document.getElementById("selected-count"),
    filterAllCount: document.getElementById("filter-all-count"),
    filterSelectedCount: document.getElementById("filter-selected-count"),
    filterHiddenCount: document.getElementById("filter-hidden-count"),
    galleryGrid: document.getElementById("gallery-grid"),
    galleryEmpty: document.getElementById("gallery-empty"),
    refreshBtn: document.getElementById("refresh-btn"),
    goCameraBtn: document.getElementById("go-camera-btn"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;
  function showToast(text) {
    els.toast.textContent = text;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), 2100);
  }

  function triggerFlash() {
    els.flash.classList.add("on");
    requestAnimationFrame(() => {
      setTimeout(() => els.flash.classList.remove("on"), 40);
    });
  }

  function setView(name) {
    state.view = name;
    document.querySelectorAll(".view").forEach((el) => {
      el.classList.toggle("active", el.id === `${name}-view`);
    });
    document.querySelectorAll(".tab").forEach((el) => {
      el.classList.toggle("active", el.dataset.view === name);
    });
    if (name === "gallery") {
      refreshPhotos();
    } else if (!state.stream) {
      startCamera();
    }
  }

  function stopCamera() {
    if (state.stream) {
      state.stream.getTracks().forEach((t) => t.stop());
      state.stream = null;
    }
  }

  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      els.cameraFallback.hidden = false;
      els.flipBtn.disabled = true;
      return;
    }
    stopCamera();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: state.facingMode },
          width: { ideal: 1920 },
          height: { ideal: 1080 },
        },
        audio: false,
      });
      state.stream = stream;
      els.video.srcObject = stream;
      els.cameraFallback.hidden = true;
      els.flipBtn.disabled = false;
    } catch (_err) {
      els.cameraFallback.hidden = false;
    }
  }

  function canvasToJpegBlob(source, srcW, srcH) {
    const scale = Math.min(1, MAX_DIM / Math.max(srcW, srcH));
    const w = Math.max(1, Math.round(srcW * scale));
    const h = Math.max(1, Math.round(srcH * scale));
    els.canvas.width = w;
    els.canvas.height = h;
    const ctx = els.canvas.getContext("2d");
    ctx.drawImage(source, 0, 0, w, h);
    return new Promise((resolve, reject) => {
      els.canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error("Could not encode photo"))),
        "image/jpeg",
        JPEG_QUALITY
      );
    });
  }

  async function uploadBlob(blob) {
    const res = await fetch("/api/photos", {
      method: "POST",
      headers: { "Content-Type": blob.type || "image/jpeg" },
      body: blob,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || "Upload failed");
    }
    return res.json();
  }

  async function captureFromCamera() {
    if (state.uploading) return;
    if (!state.stream || !els.video.videoWidth) {
      els.fileInput.click();
      return;
    }
    state.uploading = true;
    els.shutterBtn.disabled = true;
    triggerFlash();
    try {
      const blob = await canvasToJpegBlob(els.video, els.video.videoWidth, els.video.videoHeight);
      const created = await uploadBlob(blob);
      state.photos.unshift(created);
      renderGallery();
      showToast("Added to tonight’s slideshow");
    } catch (err) {
      showToast(err.message || "Could not save photo");
    } finally {
      state.uploading = false;
      els.shutterBtn.disabled = false;
    }
  }

  async function handleFileSelection(files) {
    if (!files || !files.length) return;
    let added = 0;
    for (const file of files) {
      try {
        let blob = file;
        if (typeof createImageBitmap === "function") {
          const bitmap = await createImageBitmap(file);
          blob = await canvasToJpegBlob(bitmap, bitmap.width, bitmap.height);
          bitmap.close();
        }
        const created = await uploadBlob(blob);
        state.photos.unshift(created);
        added += 1;
      } catch (err) {
        showToast(err.message || "Upload failed");
      }
    }
    if (added > 0) {
      renderGallery();
      showToast(added === 1 ? "Added to tonight’s slideshow" : `Added ${added} photos`);
    }
    els.fileInput.value = "";
  }

  async function refreshPhotos() {
    try {
      const res = await fetch("/api/photos", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      state.photos = Array.isArray(data.photos) ? data.photos : [];
      renderGallery();
    } catch (_err) {
      // Quietly retry on next poll
    }
  }

  async function togglePhoto(photo) {
    const previous = photo.selected;
    photo.selected = !previous;
    renderGallery();
    try {
      const res = await fetch(`/api/photos/${photo.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ selected: photo.selected }),
      });
      if (!res.ok) {
        throw new Error("Could not update photo");
      }
      const updated = await res.json();
      photo.selected = updated.selected;
      renderGallery();
      showToast(photo.selected ? "Back in slideshow" : "Hidden from slideshow");
    } catch (_err) {
      photo.selected = previous;
      renderGallery();
      showToast("Failed to save change");
    }
  }

  function relativeTime(tsSeconds) {
    const diff = Math.max(0, Math.round(Date.now() / 1000 - tsSeconds));
    if (diff < 60) return "just now";
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    return `${Math.floor(diff / 3600)}h ago`;
  }

  function renderGallery() {
    const total = state.photos.length;
    const selected = state.photos.filter((p) => p.selected).length;
    const hidden = total - selected;

    els.selectedCount.textContent = String(selected);
    els.filterAllCount.textContent = String(total);
    els.filterSelectedCount.textContent = String(selected);
    els.filterHiddenCount.textContent = String(hidden);

    const visible = state.photos.filter((p) => {
      if (state.filter === "selected") return p.selected;
      if (state.filter === "hidden") return !p.selected;
      return true;
    });

    els.galleryGrid.innerHTML = "";
    els.galleryEmpty.hidden = visible.length > 0;

    for (const photo of visible) {
      const card = document.createElement("button");
      card.type = "button";
      card.className = photo.selected ? "photo-card" : "photo-card hidden";
      card.setAttribute("aria-pressed", String(photo.selected));
      card.setAttribute("aria-label", photo.selected ? "Hide photo from slideshow" : "Show photo in slideshow");

      const img = document.createElement("img");
      img.src = photo.url;
      img.alt = "Singer photo";
      img.loading = "lazy";
      card.appendChild(img);

      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = photo.selected ? "✓" : "×";
      card.appendChild(badge);

      const tag = document.createElement("span");
      tag.className = "status-tag";
      tag.textContent = photo.selected ? relativeTime(photo.created_at) : "Hidden";
      card.appendChild(tag);

      card.addEventListener("click", () => togglePhoto(photo));
      els.galleryGrid.appendChild(card);
    }
  }

  // Wire UI
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });
  document.querySelectorAll(".filter-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      state.filter = chip.dataset.filter;
      document.querySelectorAll(".filter-chip").forEach((c) => {
        c.classList.toggle("active", c === chip);
      });
      renderGallery();
    });
  });

  els.countPill.addEventListener("click", () => setView("gallery"));
  els.goCameraBtn.addEventListener("click", () => setView("camera"));
  els.shutterBtn.addEventListener("click", captureFromCamera);
  els.flipBtn.addEventListener("click", () => {
    state.facingMode = state.facingMode === "environment" ? "user" : "environment";
    startCamera();
  });
  els.fileInput.addEventListener("change", (ev) => handleFileSelection(ev.target.files));
  els.refreshBtn.addEventListener("click", refreshPhotos);

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  startCamera();
  refreshPhotos();
  setInterval(refreshPhotos, 5000);
})();
