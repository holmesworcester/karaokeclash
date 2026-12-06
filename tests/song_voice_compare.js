// One four-channel file carries two stereo auditions on the same media sample clock.
(() => {
  const jump = document.querySelector('#voice-example');
  if (jump) {
    const select = () => { jump.value = location.hash.slice(1); };
    jump.addEventListener('change', () => { if (jump.value) location.hash = jump.value; });
    window.addEventListener('hashchange', select);
    select();
  }
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) return;
  let context;
  let latestPlay = 0;
  for (const group of document.querySelectorAll('[data-comparison]')) {
    const audio = group.querySelector('audio');
    const buttons = [...group.querySelectorAll('button')];
    let gains;
    group.hidden = false;
    for (const [index, button] of buttons.entries()) {
      button.addEventListener('click', async () => {
        const request = ++latestPlay;
        try {
          context ||= new Audio();
          if (!gains) {
            const source = context.createMediaElementSource(audio);
            const channels = context.createChannelSplitter(4);
            source.connect(channels);
            gains = buttons.map((_, i) => {
              const gain = context.createGain();
              gain.gain.value = 0;
              const stereo = context.createChannelMerger(2);
              channels.connect(stereo, 2 * i, 0);
              channels.connect(stereo, 2 * i + 1, 1);
              stereo.connect(gain);
              gain.connect(context.destination);
              return gain;
            });
            audio.src = group.dataset.comparison;
          }
          for (const [i, gain] of gains.entries()) {
            gain.gain.cancelScheduledValues(context.currentTime);
            gain.gain.setTargetAtTime(i === index ? 1 : 0, context.currentTime, 0.003);
            buttons[i].setAttribute('aria-pressed', String(i === index));
          }
          audio.hidden = false;
          await context.resume();
          if (request === latestPlay && audio.paused) await audio.play();
        } catch {
          audio.pause();
          group.querySelector('[role=status]').textContent = 'Use the original-then-desk player below.';
        }
      });
    }
  }
})();
