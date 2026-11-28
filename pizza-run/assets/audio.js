// Pizza Run – 8-Bit-Audio (Web Audio API, alles live synthetisiert, keine Dateien).
// Kanäle wie bei einer alten Konsole: 2x Pulswelle (Melodie/Effekte), Dreieck (Bass), Rauschen (Drums).
// Wird von main.rs per include_str! eingebettet und stellt window.pizzaAudio bereit.
(() => {
  if (window.pizzaAudio) return;

  let ctx = null, master = null, sfxBus = null, musicBus = null, noiseBuf = null;
  const waves = {};
  let muted = false;
  try { muted = localStorage.getItem("pizzarun-muted") === "1"; } catch (e) {}

  // ---------- Grundbausteine ----------
  function init() {
    if (ctx) {
      if (ctx.state === "suspended") ctx.resume();
      return true;
    }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return false;
    ctx = new AC();
    master = ctx.createGain();
    master.gain.value = muted ? 0 : 0.55;
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -14;
    master.connect(comp);
    comp.connect(ctx.destination);
    sfxBus = ctx.createGain();
    sfxBus.gain.value = 0.8;
    sfxBus.connect(master);
    musicBus = ctx.createGain();
    musicBus.gain.value = 0.3;
    musicBus.connect(master);
    // Rauschen (1 s weißes Rauschen, "metallisch" wie ein LFSR durch Sample & Hold)
    noiseBuf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
    const d = noiseBuf.getChannelData(0);
    let v = 0;
    for (let i = 0; i < d.length; i++) {
      if (i % 4 === 0) v = Math.random() * 2 - 1;
      d[i] = v;
    }
    // Pulswellen mit 12,5 %, 25 % und 50 % Tastgrad
    for (const duty of [0.125, 0.25, 0.5]) {
      const n = 48, re = new Float32Array(n), im = new Float32Array(n);
      for (let k = 1; k < n; k++) re[k] = (2 / (k * Math.PI)) * Math.sin(k * Math.PI * duty);
      waves[duty] = ctx.createPeriodicWave(re, im);
    }
    return true;
  }

  const midi = (m) => 440 * Math.pow(2, (m - 69) / 12);

  /** Ein Ton: Welle, Startfrequenz → Endfrequenz, Startzeit, Dauer, Lautstärke */
  function tone(wave, f0, f1, t, dur, vol, bus) {
    const o = ctx.createOscillator();
    if (typeof wave === "number") o.setPeriodicWave(waves[wave]);
    else o.type = wave;
    o.frequency.setValueAtTime(f0, t);
    if (f1 !== f0) o.frequency.exponentialRampToValueAtTime(Math.max(f1, 20), t + dur);
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + 0.006);
    g.gain.setValueAtTime(vol, t + dur * 0.6);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g);
    g.connect(bus || sfxBus);
    o.start(t);
    o.stop(t + dur + 0.02);
  }

  function noise(t, dur, vol, freq, type, bus) {
    const s = ctx.createBufferSource();
    s.buffer = noiseBuf;
    const f = ctx.createBiquadFilter();
    f.type = type || "highpass";
    f.frequency.value = freq;
    const g = ctx.createGain();
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    s.connect(f);
    f.connect(g);
    g.connect(bus || sfxBus);
    s.start(t, Math.random() * 0.5);
    s.stop(t + dur + 0.02);
  }

  function arp(notes, t, step, wave, vol, len) {
    notes.forEach((m, i) => tone(wave, midi(m), midi(m), t + i * step, len || step * 0.95, vol));
  }

  // ---------- Soundeffekte ----------
  const sfx = {
    start(t) { arp([60, 64, 67, 72, 76, 79, 84], t, 0.05, 0.25, 0.16); },
    jump(t) { tone(0.25, 260, 760, t, 0.16, 0.18); },
    land(t) { tone("triangle", 140, 50, t, 0.07, 0.22); noise(t, 0.04, 0.08, 1200, "lowpass"); },
    pizza(t) {
      arp([88, 91, 96], t, 0.055, 0.125, 0.14);
      tone(0.5, midi(100), midi(100), t + 0.165, 0.12, 0.06);
    },
    hit(t) {
      noise(t, 0.28, 0.45, 1800, "lowpass");
      tone(0.5, 330, 55, t, 0.32, 0.22);
      // kurzes T-Rex-Fauchen
      tone("sawtooth", 150, 70, t + 0.08, 0.35, 0.10);
      noise(t + 0.08, 0.3, 0.12, 500, "bandpass");
    },
    warn(t) { tone(0.5, 880, 880, t, 0.06, 0.09); tone(0.5, 880, 880, t + 0.11, 0.06, 0.09); },
    levelup(t) { arp([72, 76, 79, 84, 79, 84, 88], t, 0.06, 0.25, 0.15); },
    win(t) {
      // Sieger-Fanfare: Auftakt, Dur-Lauf, langer Schlussakkord
      arp([67, 67, 67], t, 0.11, 0.25, 0.15, 0.09);
      arp([72, 76, 79, 84], t + 0.36, 0.13, 0.25, 0.16, 0.12);
      tone(0.25, midi(88), midi(88), t + 0.9, 0.9, 0.15);
      tone(0.125, midi(84), midi(84), t + 0.9, 0.9, 0.08);
      tone(0.5, midi(79), midi(79), t + 0.9, 0.9, 0.06);
      tone("triangle", midi(48), midi(48), t + 0.36, 0.5, 0.3);
      tone("triangle", midi(36), midi(36), t + 0.9, 0.9, 0.32);
      [0, 0.36, 0.62, 0.9].forEach((d) => noise(t + d, 0.1, 0.12, 6000, "highpass"));
    },
    gameover(t) {
      // Brüllen + absteigende Melodie
      tone("sawtooth", 120, 45, t, 0.7, 0.18);
      tone("sawtooth", 126, 48, t, 0.7, 0.12);
      noise(t, 0.6, 0.3, 400, "bandpass");
      arp([67, 64, 60, 55], t + 0.45, 0.17, 0.5, 0.15, 0.16);
      tone("triangle", midi(43), midi(31), t + 1.13, 0.6, 0.3);
    },
  };

  // ---------- Chiptune-Musik ----------
  // A-Moll: Am – F – C – G | Am – F – C – E  (8 Takte à 8 Achtel)
  const _ = null;
  const LEAD = [
    69, _, 72, _, 76, 74, 72, _,   72, _, 69, _, 65, 67, 69, _,
    67, _, 72, _, 76, _, 79, 77,   76, 74, 71, _, 74, _, 71, 67,
    81, _, 79, 76, 77, 76, 74, 72, 74, 72, 69, _, 72, _, 77, _,
    76, _, 79, _, 84, _, 83, 79,   80, _, 76, _, 71, _, 68, _,
  ];
  const ROOTS = [45, 41, 48, 43, 45, 41, 48, 40];
  const ARP = { 45: [0, 3, 7], 41: [0, 4, 7], 48: [0, 4, 7], 43: [0, 4, 7], 40: [0, 4, 7] };

  let playing = false, tempo = 1, step = 0, nextTime = 0, timer = null;

  function scheduleStep(i, t) {
    const len = 60 / (150 * tempo) / 2; // Achtelnote
    const bar = Math.floor(i / 8) % 8, pos = i % 8;
    const root = ROOTS[bar];
    // Melodie (Puls 25 %)
    const m = LEAD[i % 64];
    if (m !== null) {
      let held = 1;
      while (held < 3 && LEAD[(i + held) % 64] === null) held++;
      tone(0.25, midi(m), midi(m), t, len * held * 0.92, 0.13, musicBus);
      tone(0.125, midi(m) * 1.004, midi(m) * 1.004, t + 0.012, len * held * 0.85, 0.035, musicBus); // Echo/Chorus
    }
    // Bass (Dreieck), Oktavsprünge
    const b = root + (pos % 2 ? 12 : 0);
    tone("triangle", midi(b), midi(b), t, len * 0.9, 0.32, musicBus);
    // leises Arpeggio (Puls 12,5 %) auf Sechzehnteln
    const ch = ARP[root];
    for (let k = 0; k < 2; k++) {
      const n = root + 24 + ch[(pos * 2 + k) % 3];
      tone(0.125, midi(n), midi(n), t + k * len / 2, len / 2 * 0.8, 0.025, musicBus);
    }
    // Drums (Rauschen + Dreieck-Kick)
    if (pos === 0 || pos === 4) tone("triangle", 160, 40, t, 0.12, 0.45, musicBus);
    if (pos === 2 || pos === 6) noise(t, 0.12, 0.22, 1500, "bandpass", musicBus);
    noise(t, 0.03, pos % 2 ? 0.05 : 0.09, 7000, "highpass", musicBus);
  }

  function pump() {
    if (!playing) return;
    while (nextTime < ctx.currentTime + 0.12) {
      scheduleStep(step, nextTime);
      nextTime += 60 / (150 * tempo) / 2;
      step++;
    }
  }

  // App im Hintergrund / Tab versteckt → Ton anhalten
  document.addEventListener("visibilitychange", () => {
    if (!ctx) return;
    if (document.hidden) ctx.suspend();
    else ctx.resume();
  });

  // ---------- öffentliche Schnittstelle ----------
  window.pizzaAudio = {
    unlock() { init(); },
    play(name) {
      if (!init() || !sfx[name]) return;
      sfx[name](ctx.currentTime + 0.005);
    },
    music(on) {
      if (!init()) return;
      if (on && !playing) {
        playing = true;
        step = 0;
        nextTime = ctx.currentTime + 0.3;
        timer = setInterval(pump, 25);
      } else if (!on && playing) {
        playing = false;
        clearInterval(timer);
      }
    },
    tempo(x) { tempo = Math.max(0.7, Math.min(1.6, x)); },
    toggleMute() {
      muted = !muted;
      try { localStorage.setItem("pizzarun-muted", muted ? "1" : "0"); } catch (e) {}
      if (init()) master.gain.setTargetAtTime(muted ? 0 : 0.55, ctx.currentTime, 0.02);
      return muted;
    },
    isMuted() { return muted; },
  };
})();
