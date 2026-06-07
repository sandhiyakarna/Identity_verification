/**
 * AudioNode — Web Audio API 880Hz alert trigger
 * Plays audio feedback tones for verification results.
 * 880Hz alert for FAKE/REJECT, pleasant tone for APPROVE.
 */
import { useEffect, useRef } from "react";

const TONE_CONFIGS = {
  success: {
    frequencies: [523.25, 659.25, 783.99], // C5, E5, G5 — pleasant major chord
    durations: [0.15, 0.15, 0.3],
    gaps: [0.05, 0.05],
    gain: 0.3,
    type: "sine",
  },
  alert: {
    frequencies: [880, 880, 880], // 880Hz — alert tone (as per FR-LIV-002)
    durations: [0.15, 0.15, 0.25],
    gaps: [0.08, 0.08],
    gain: 0.4,
    type: "square",
  },
  warning: {
    frequencies: [440, 550],
    durations: [0.2, 0.3],
    gaps: [0.1],
    gain: 0.35,
    type: "sawtooth",
  },
};

let _audioCtx = null;

function getAudioContext() {
  if (!_audioCtx || _audioCtx.state === "closed") {
    _audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  }
  return _audioCtx;
}

function playTone(config) {
  try {
    const ctx = getAudioContext();
    if (ctx.state === "suspended") {
      ctx.resume();
    }

    let startTime = ctx.currentTime + 0.05;

    config.frequencies.forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.type = config.type;
      osc.frequency.setValueAtTime(freq, startTime);

      const duration = config.durations[i] || 0.2;
      gain.gain.setValueAtTime(0, startTime);
      gain.gain.linearRampToValueAtTime(config.gain, startTime + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.001, startTime + duration);

      osc.start(startTime);
      osc.stop(startTime + duration);

      startTime += duration + (config.gaps[i] || 0);
    });
  } catch (err) {
    // Web Audio API not available (SSR, test env, etc.)
    console.warn("[AudioNode] Playback failed:", err.message);
  }
}

/**
 * AudioNode component — plays a tone when mounted (if autoPlay)
 * or when tone prop changes.
 *
 * @param {Object} props
 * @param {string} props.tone — "success" | "alert" | "warning"
 * @param {boolean} props.autoPlay
 */
export default function AudioNode({ tone = "alert", autoPlay = false }) {
  const playedRef = useRef(false);

  useEffect(() => {
    if (autoPlay && !playedRef.current) {
      const config = TONE_CONFIGS[tone];
      if (config) {
        playTone(config);
        playedRef.current = true;
      }
    }
  }, [tone, autoPlay]);

  useEffect(() => {
    playedRef.current = false;
  }, [tone]);

  return null; // No visual output — audio only
}

/**
 * Programmatically trigger an audio tone from outside React.
 * @param {"success"|"alert"|"warning"} tone
 */
export function triggerTone(tone) {
  const config = TONE_CONFIGS[tone];
  if (config) playTone(config);
}
