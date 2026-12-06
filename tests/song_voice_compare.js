(() => {
  const jump = document.querySelector('#voice-example');
  if (jump) {
    const select = () => { jump.value = location.hash.slice(1); };
    jump.addEventListener('change', () => { if (jump.value) location.hash = jump.value; });
    window.addEventListener('hashchange', select);
    select();
  }
  document.addEventListener('play', e => {
    if (e.target.tagName === 'AUDIO') {
      for (const audio of document.querySelectorAll('audio')) if (audio !== e.target) audio.pause();
    }
  }, true);
  for (const group of document.querySelectorAll('.comparison')) {
    const takes = [...group.querySelectorAll('audio')];
    const button = group.querySelector('[data-switch]');
    const playing = () => takes.find(audio => !audio.paused && !audio.ended);
    for (const take of takes) {
      for (const event of ['play', 'pause', 'ended']) {
        take.addEventListener(event, () => { button.hidden = !playing(); });
      }
    }
    button.addEventListener('click', () => {
      const source = playing();
      if (!source) return;
      const target = takes.find(take => take !== source);
      source.pause();
      target.currentTime = source.currentTime;
      target.play().catch(() => { button.hidden = true; });
    });
  }
  for (const button of document.querySelectorAll('button[data-cue]')) {
    button.addEventListener('click', () => {
      const audio = document.getElementById(button.getAttribute('aria-controls'));
      audio.currentTime = Number(button.dataset.cue);
      audio.play().catch(() => {});
    });
  }
})();
