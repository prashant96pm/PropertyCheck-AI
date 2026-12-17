"use client";
// Voice for BhuVani, using the browser's own speech services (Web Speech API).
// Speech-to-text: SpeechRecognition (Chrome, Edge, Safari). Text-to-speech: speechSynthesis (all modern browsers),
// using the voices installed on the user's device. Nothing here calls our backend.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";

/** Speech locale for each app language. */
export const SPEECH_LANG: Record<string, string> = {
  en: "en-IN", hi: "hi-IN", bn: "bn-IN", mr: "mr-IN", te: "te-IN", ta: "ta-IN", gu: "gu-IN",
  kn: "kn-IN", ml: "ml-IN", or: "or-IN", pa: "pa-IN", as: "as-IN", kok: "kok-IN",
};

type RecognitionResultList = ArrayLike<{ isFinal: boolean } & ArrayLike<{ transcript: string }>>;
type RecognitionEvent = { resultIndex: number; results: RecognitionResultList };
type RecognitionErrorEvent = { error: string };
type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean; maxAlternatives: number;
  start: () => void; stop: () => void; abort: () => void;
  onresult: ((e: RecognitionEvent) => void) | null; onerror: ((e: RecognitionErrorEvent) => void) | null; onend: (() => void) | null;
};

function recognitionCtor(): (new () => Recognition) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

const noSubscribe = () => () => {};
/** True in browsers that offer speech recognition; false on the server. */
const useHasRecognition = () => useSyncExternalStore(noSubscribe, () => !!recognitionCtor(), () => false);
/** True in browsers that offer speech synthesis; false on the server. */
const useHasSynthesis = () => useSyncExternalStore(noSubscribe, () => typeof window !== "undefined" && !!window.speechSynthesis, () => false);

export type ListenError = "not-allowed" | "no-speech" | "language-not-supported" | "network" | "other";

/** Speech-to-text. `onText` gets the running transcript; `onFinal` the finished one. */
export function useSpeechInput(lang: string, onText: (text: string) => void, onFinal: (text: string) => void) {
  const supported = useHasRecognition();
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<ListenError | null>(null);
  const rec = useRef<Recognition | null>(null);
  const cbs = useRef({ onText, onFinal });
  useLayoutEffect(() => {
    cbs.current = { onText, onFinal };
  });
  useEffect(() => () => rec.current?.abort(), []);

  const start = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor || listening) return;
    window.speechSynthesis?.cancel();
    const r = new Ctor();
    r.lang = SPEECH_LANG[lang] || "en-IN";
    r.interimResults = true;
    r.continuous = false;
    r.maxAlternatives = 1;
    let finalText = "";
    r.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) finalText += res[0].transcript;
        else interim += res[0].transcript;
      }
      cbs.current.onText((finalText + interim).trim());
    };
    r.onerror = (e) => {
      const code = e.error;
      if (code === "aborted") return;
      setError(code === "not-allowed" || code === "service-not-allowed" ? "not-allowed"
        : code === "no-speech" || code === "audio-capture" ? "no-speech"
        : code === "language-not-supported" ? "language-not-supported"
        : code === "network" ? "network" : "other");
    };
    r.onend = () => {
      setListening(false);
      rec.current = null;
      if (finalText.trim()) cbs.current.onFinal(finalText.trim());
    };
    setError(null);
    rec.current = r;
    try {
      r.start();
      setListening(true);
    } catch {
      setError("other");
    }
  }, [lang, listening]);

  const stop = useCallback(() => rec.current?.stop(), []);
  return { supported, listening, error, start, stop, clearError: () => setError(null) };
}

/** Markdown answer -> text that sounds right when read aloud. */
export function speakableText(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[*_`#>|[\]]/g, " ")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/^\s*\d+\.\s+/gm, "")
    .replace(/\s*(→|->)\s*/g, ", ")
    .replace(/[ \t]+/g, " ")
    .trim();
}

/** Split into pieces short enough for every engine (Chrome stops long utterances after ~15 s). */
function chunks(text: string, max = 220): string[] {
  const out: string[] = [];
  for (const line of text.split(/\n+/)) {
    const parts = line.match(/[^.!?।॥]+[.!?।॥]*\s*/g) || [line];
    let cur = "";
    for (const p of parts) {
      if ((cur + p).length > max && cur) {
        out.push(cur.trim());
        cur = "";
      }
      cur += p;
    }
    if (cur.trim()) out.push(cur.trim());
  }
  return out;
}

function pickVoice(lang: string): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices();
  const want = (SPEECH_LANG[lang] || "en-IN").toLowerCase();
  const base = want.split("-")[0];
  return (
    voices.find((v) => v.lang.toLowerCase().replace("_", "-") === want) ||
    voices.find((v) => v.lang.toLowerCase().split(/[-_]/)[0] === base) ||
    null
  );
}

/** Text-to-speech with the device's voices. `speaking` holds the id of the message being read. */
export function useSpeechOutput(lang: string) {
  const supported = useHasSynthesis();
  const [hasVoice, setHasVoice] = useState(true);
  const [speaking, setSpeaking] = useState<string | null>(null);
  const run = useRef(0);

  useEffect(() => {
    if (typeof window === "undefined" || !window.speechSynthesis) return;
    const check = () => {
      const voices = window.speechSynthesis.getVoices();
      // Voices load asynchronously; until they do, assume one exists.
      setHasVoice(voices.length === 0 || !!pickVoice(lang));
    };
    queueMicrotask(check);
    window.speechSynthesis.addEventListener("voiceschanged", check);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", check);
  }, [lang]);
  useEffect(() => () => window.speechSynthesis?.cancel(), []);

  const stop = useCallback(() => {
    run.current++;
    window.speechSynthesis?.cancel();
    setSpeaking(null);
  }, []);

  const speak = useCallback((id: string, markdown: string) => {
    const synth = window.speechSynthesis;
    if (!synth) return;
    synth.cancel();
    const my = ++run.current;
    const voice = pickVoice(lang);
    const pieces = chunks(speakableText(markdown));
    if (!pieces.length) return;
    setSpeaking(id);
    pieces.forEach((text, i) => {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = voice?.lang || SPEECH_LANG[lang] || "en-IN";
      if (voice) u.voice = voice;
      u.rate = 1;
      if (i === pieces.length - 1) u.onend = () => { if (run.current === my) setSpeaking(null); };
      u.onerror = () => { if (run.current === my) setSpeaking(null); };
      synth.speak(u);
    });
  }, [lang]);

  return { supported, hasVoice, speaking, speak, stop };
}
