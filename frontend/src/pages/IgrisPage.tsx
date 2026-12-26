import { ProjectFacts } from './ProjectFacts';
import { useCallback, useEffect, useRef, useState } from 'react';
import type React from 'react';
import { Brain, Crosshair, Eye, Gauge, History, Keyboard, MessageSquare, Mic, MicOff, Play, Power, Send, Settings2, Square, X } from 'lucide-react';
import { authHeaders, synthesizeSpeech, transcribeAudio } from '../lib/api';
import { checkLink, fetchHistory, hub, isSynced, listenOnce, loadLink, logTurn, onPhone, saveLink, speakNative, stopNative, type HistoryEntry, type PhoneLink } from '../lib/phone';
import { talonCommand } from '../lib/talonCommand';
import { LANGUAGE_OPTIONS, browserVoiceMatches, languageForVoice, languageInstruction, normalizeVoiceLang, previewSample, type VoiceLang } from '../lib/voices';
import { drawSphere, fire, makeMesh } from '../lib/neuralSphere';
import { isBargeIn, isPastEcho, tooShortToJudge } from '../lib/echo';
import { NeuralOrb } from '../lib/neuralOrb';
import { IgrisTour, VOICE } from '../components/IgrisTour';
import { ModelsPanel } from '../components/ModelsPanel';
import { AccessIdentityPanel, AutopilotPanel, CodingPanel, ConnectorsPanel, KnowledgePanel, MeetingPanel, MissionsPanel, PermissionsPanel, ResearchPanel, UpdatesPanel } from '../components/Phase1Panels';
import { IN_APP, VisionMode, visionFrame } from '../components/VisionMode';
import { OrbParams, demoFrame, resolveOrbState, splitStatusFrames, type Effort, type OrbEvent, type OrbState } from '../lib/orbStates';
import '@fontsource-variable/geist';
import '@fontsource-variable/unbounded';

/**
 * Igris voice mode — a holographic HUD around a reactive core.
 * Loop: listen (browser VAD) -> transcribe -> stream reply (OmniRoute cloud
 * combo, local model as backup) -> speak sentence by sentence -> listen.
 * Rings are SVG rotated by CSS (GPU, crisp at any DPI); the core is the v3
 * neural orb (WebGL, lib/neuralOrb.ts), with the classic canvas web as fallback.
 */

const REPO = 'github.com/tonyb760/Igris';

type Phase = 'idle' | 'listening' | 'thinking' | 'speaking';
type Look = 'orb' | 'humanoid';
type Line = { role: 'user' | 'igris' | 'system'; text: string; meta?: string };

const ACCENTS = {
  igris: { label: 'Aurora', c: '#8b9dff', c2: '#5eead4' },
  neon: { label: 'Ocean', c: '#38bdf8', c2: '#818cf8' },
  arc: { label: 'Glacier', c: '#22d3ee', c2: '#a5f3fc' },
  crimson: { label: 'Rose', c: '#fb7185', c2: '#f9a8d4' },
  gold: { label: 'Amber', c: '#fbbf24', c2: '#fdba74' },
  emerald: { label: 'Emerald', c: '#34d399', c2: '#a7f3d0' },
  violet: { label: 'Violet', c: '#a78bfa', c2: '#f0abfc' },
} as const;
type Accent = keyof typeof ACCENTS;

const KOKORO_VOICES = [
  ['af_heart', 'Heart — American female (best)'],
  ['af_bella', 'Bella — American female'],
  ['af_nicole', 'Nicole — American female'],
  ['af_sarah', 'Sarah — American female'],
  ['bf_emma', 'Emma — British female'],
  ['bf_isabella', 'Isabella — British female'],
  ['am_fenrir', 'Fenrir — American male'],
  ['am_michael', 'Michael — American male'],
  ['am_puck', 'Puck — American male'],
  ['am_adam', 'Adam — American male (weaker)'],
  ['bm_george', 'George — British male'],
  ['bm_fable', 'Fable — British male'],
  ['bm_lewis', 'Lewis — British male (weaker)'],
  ['hf_alpha', 'Alpha — Hindi female'],
  ['hm_omega', 'Omega — Hindi male'],
  ['ff_siwis', 'Siwis — French female'],
  ['ef_dora', 'Dora — Spanish female'],
  ['em_alex', 'Alex — Spanish male'],
  ['em_santa', 'Santa — Spanish male'],
  ['if_sara', 'Sara — Italian female'],
  ['im_nicola', 'Nicola — Italian male'],
] as const;

const IGRIS_VOICES = [
  ['en-US-ChristopherNeural', 'Christopher — US male (default, deep)'],
  ['en-US-AndrewNeural', 'Andrew — US male (warm)'],
  ['en-US-BrianNeural', 'Brian — US male'],
  ['en-US-GuyNeural', 'Guy — US male (news)'],
  ['en-US-RogerNeural', 'Roger — US male'],
  ['en-US-EricNeural', 'Eric — US male'],
  ['en-GB-OliverNeural', 'Oliver — UK male'],
  ['en-IN-PrabhatNeural', 'Prabhat — India male'],
  ['en-US-AvaNeural', 'Ava — US female'],
  ['en-US-EmmaNeural', 'Emma — US female'],
  ['en-GB-HollieNeural', 'Hollie — UK female'],
  ['en-IN-NeerjaNeural', 'Neerja — India female'],
  ['fr-FR-YvesNeural', 'Yves — French male'],
  ['fr-FR-YvetteNeural', 'Yvette — French female'],
  ['es-ES-AlvaroNeural', 'Álvaro — Spanish male'],
  ['es-ES-ElviraNeural', 'Elvira — Spanish female'],
  ['es-ES-XimenaNeural', 'Ximena — Spanish female'],
  ['it-IT-DiegoNeural', 'Diego — Italian male'],
  ['it-IT-IsabellaNeural', 'Isabella — Italian female'],
  ['de-DE-ChristophNeural', 'Christoph — German male'],
  ['de-DE-TanjaNeural', 'Tanja — German female'],
] as const;

type CatalogVoice = {
  id: string;
  engine: 'igris' | 'kokoro';
  name: string;
  language: string;
  gender?: string;
  grade?: string;
  installed?: boolean;
  downloadable?: boolean;
};
type VoiceCatalogPack = {
  id: string;
  label: string;
  language: string;
  description: string;
  recommended: boolean;
  enabled: boolean;
  voices: CatalogVoice[];
};
type VoiceCatalog = {
  packs: VoiceCatalogPack[];
  enabled: string[];
  recommended: string[];
  downloading: boolean;
};

type Settings = {
  accent: Accent;
  ears: 'browser' | 'whisper'; // browser = Edge/Chrome cloud recognition, live + fast
  lang: VoiceLang;
  sttAccuracy: 'fast' | 'accurate'; // desktop microphone Whisper model
  mic: string; // audioinput deviceId for the HUD; '' = system default
  engine: 'igris' | 'browser' | 'kokoro';
  browserVoice: string; // '' = best British voice available
  kokoroVoice: string;
  igrisVoice: string; // Edge neural voice for the Igris engine
  rate: number;
  model: 'igris-free' | 'qwen3.5:2b';
  replyStyle: 'short' | 'detailed';
  hideReply: 'off' | '5' | '10' | '30'; // seconds before the reply overlay fades away
  callMe: string;
  creator: string; // used only on this PC, never sent to the cloud model
  wakeWord: boolean;
  sensitivity: number; // 1 (noisy room) .. 5 (quiet room)
  pauseMs: number; // silence that ends your sentence
  bargeIn: boolean; // talking while Igris speaks interrupts it
  orb: 'neural' | 'classic'; // neural = v3 particle orb (WebGL), classic = filament web
  paletteShortcut: 'off' | 'KeyJ' | 'KeyL';
};

const DEFAULTS: Settings = {
  accent: 'igris',
  ears: 'browser',
  lang: 'en-IN',
  sttAccuracy: 'fast',
  mic: '',
  engine: 'igris',
  browserVoice: '',
  kokoroVoice: 'bm_george',
  igrisVoice: 'en-US-ChristopherNeural',
  rate: 1.05,
  model: 'igris-free',
  replyStyle: 'short',
  hideReply: '10',
  callMe: 'sir',
  creator: '',
  wakeWord: false,
  sensitivity: 3,
  pauseMs: 3500,
  bargeIn: true,
  orb: 'neural',
  paletteShortcut: 'off',
};

const LOCAL_MODEL = 'qwen3.5:2b';
const ONSET_MS = 120;
const MAX_UTTERANCE_MS = 20000;
const IDLE_RECORDER_RESET_MS = 12000;
const HISTORY_LIMIT = 12;
const FRESH_KEY = 'igris.freshFrom'; // history before this (unix s) isn't sent to the model
const NEW_CHAT = /^\W*(igris\W+)?(start (a )?)?(new|fresh) (conversation|chat)\W*$|^\W*(igris\W+)?forget (this|our) (conversation|chat)\W*$/i;
const FOLLOW_UP_MS = 30000; // wake word needed again after 30 s of quiet
// Saying just one of these while Igris talks stops it, with no reply.
const LEARN_VOICE = /\b(learn|train on|record|set up|remember) my voice\b/i;
const STOP_WORDS = /^\s*(ok(ay)?\s+)?((igris|igris)\s+)?(stop|wait|hold on|enough|shut up|quiet|ruko|bas|chup)\b[\s.!,]*(igris|igris|please)?[\s.!]*$/i;
const LISTEN_OFF = /^\s*(?:ok(?:ay)?\s+)?(?:igris[,\s]+)?(?:(?:please\s+)?(?:stop|quit|pause|end|turn off|switch off|mute)\s+(?:listening|the microphone|your microphone|the mic|your mic)|(?:the\s+)?(?:microphone|mic)\s+off|mute(?:\s+the)?\s+(?:microphone|mic))\b.*$/i;
const LISTEN_ON = /^\s*(?:ok(?:ay)?\s+)?(?:igris[,\s]+)?(?:(?:please\s+)?(?:start|begin|resume|turn on|switch on)\s+(?:listening|the microphone|your microphone|the mic|your mic)|(?:the\s+)?(?:microphone|mic)\s+on|listen(?:\s+to me)?(?:\s+now)?)\b.*$/i;
const LISTEN_HINT = 'Microphone off. Say "Igris, start listening" or tap the mic to resume.';
const THRESHOLDS = [0.035, 0.026, 0.018, 0.012, 0.008];
const HUB_TABS = [
  { id: 'system', label: 'System' },
  { id: 'missions', label: 'Missions' },
  { id: 'knowledge', label: 'Knowledge' },
  { id: 'autopilot', label: 'Autopilot' },
  { id: 'research', label: 'Research' },
  { id: 'coding', label: 'Code' },
  { id: 'meeting', label: 'Meeting' },
  { id: 'connectors', label: 'Connect' },
  { id: 'permissions', label: 'Access' },
] as const;
type RightTab = (typeof HUB_TABS)[number]['id'];
const HUB_META: Record<RightTab, { kicker: string; title: string }> = {
  system: { kicker: 'Live status', title: 'System & activity' },
  missions: { kicker: 'Mission Control', title: 'Missions' },
  knowledge: { kicker: 'Second Brain', title: 'Knowledge' },
  autopilot: { kicker: 'Proactive Autopilot', title: 'Autopilot' },
  research: { kicker: 'Deep Research & Artifacts', title: 'Research' },
  coding: { kicker: 'Voice Coding Cockpit', title: 'Code' },
  meeting: { kicker: 'Meeting & Lecture Copilot', title: 'Meeting' },
  connectors: { kicker: 'Connector & MCP Hub', title: 'Connect' },
  permissions: { kicker: 'Permission Center', title: 'Permissions' },
};

type Ring = { buf: Float32Array; pos: number; rate: number; stop: () => void };

/** Ask the server whether samples [from, to) of the ring are the owner talking.
 * Raw 16-bit PCM, no encoding: the check takes ~0.3 s. Fails open. */
async function isOwnerVoice(ring: Ring, from: number, to: number): Promise<boolean> {
  const n = Math.min(Math.max(0, Math.floor(to - from)), ring.buf.length);
  if (n < ring.rate * 0.8) return true; // too short to judge
  const pcm = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const v = ring.buf[(Math.floor(from) + i) % ring.buf.length];
    pcm[i] = Math.max(-1, Math.min(1, v)) * 32767;
  }
  try {
    const r = await fetch(`${hub()}/v1/igris/voice/check?rate=${ring.rate}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/octet-stream' }),
      body: pcm,
    });
    const d = await r.json();
    console.info('[igris] voice check', d.score);
    return d.owner !== false;
  } catch {
    return true;
  }
}

function loadSettings(): Settings {
  try {
    const saved = JSON.parse(localStorage.getItem('igris.settings') || '{}');
    // Igris -> Igris: move old saved settings onto Igris's voice and colour once.
    if (saved.igris !== 2) Object.assign(saved, { igris: 2, engine: 'igris', accent: 'igris' });
    // An older build saved the humanoid as an orb style; it is a separate look now.
    if (saved.orb !== 'neural' && saved.orb !== 'classic') delete saved.orb;
    if (!['off', '5', '10', '30'].includes(saved.hideReply)) delete saved.hideReply;
    if (typeof saved.mic !== 'string') delete saved.mic;
    if (!IGRIS_VOICES.some(([id]) => id === saved.igrisVoice)) delete saved.igrisVoice;
    if (!KOKORO_VOICES.some(([id]) => id === saved.kokoroVoice)) delete saved.kokoroVoice;
    saved.lang = normalizeVoiceLang(saved.lang);
    if (!['fast', 'accurate'].includes(saved.sttAccuracy)) delete saved.sttAccuracy;
    if (typeof saved.pauseMs !== 'number' || saved.pauseMs < 3000 || saved.pauseMs > 5000) saved.pauseMs = 3500;
    return { ...DEFAULTS, ...saved };
  } catch {
    return DEFAULTS;
  }
}

function systemPrompt(s: Settings): string {
  const length =
    s.replyStyle === 'short'
      ? 'Reply in one to three short spoken sentences.'
      : 'Reply thoroughly but conversationally, in short spoken sentences.';
  // Hindi in Latin letters ("haan sir") goes to the English voice and comes out mangled.
  const language = languageInstruction(s.lang);
  return (
    'Your name is Igris: a calm, confident, precise and highly capable personal AI assistant. You are speaking out loud. ' +
    'Never call yourself Nemotron, Qwen, Gemma or any model name, and never mention NVIDIA, Google or who trained you. ' +
    'If asked who you are or who made you, say exactly: I am Igris, an Artificial Intelligence created by your creator. ' +
    // Without this it gave that line to every question about OmniRoute, models or speed.
    'Questions about your setup are not that question: say plainly that you run on free cloud models through OmniRoute, ' +
    'and if asked for something you have no tool for (like testing model speeds), say so in one sentence. ' +
    'Speech-to-text can mishear; if a request looks garbled, briefly ask the user to repeat it. ' +
    `${language} ${length} Never use markdown, lists, code blocks or emoji. ` +
    (s.callMe ? `Address the user as "${s.callMe}" occasionally. ` : '') +
    `The current time is ${new Date().toLocaleString()}.`
  );
}

function cleanForSpeech(text: string, creator = ''): string {
  const by = creator ? `created by ${creator}` : 'created by my creator';
  return text
    .replace(/<think>[\s\S]*?(<\/think>|$)/g, '')
    // ponytail: Nemotron ignores persona prompts (verified against NVIDIA's API
    // directly), so rename it in the output. Swap models if this ever leaks.
    .replace(/\b(a |an )?(large )?language model (called |named )?Nemotron\b/gi, 'Igris')
    .replace(/\bNemotron\b/gi, 'Igris')
    .replace(/\b(a |an )?(large )?language model\b/gi, 'an Artificial Intelligence')
    .replace(/\b(trained|created|made|developed|built) by (the )?(researchers |team )?(from |at )?NVIDIA( researchers| team)?/gi, by)
    // Creator name is applied here, on this PC only; the cloud model never sees it.
    .replace(/\b(created |made |built )?by (your|my|the user's) creator\b/gi, by)
    .replace(/\bbuilt on Igris\b/gi, by)
    .replace(/[*_#`>~]/g, '')
    .replace(/\[(.*?)\]\(.*?\)/g, '$1')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Yields content deltas (and the serving model) from an OpenAI-style SSE stream. */
async function* streamTokens(url: string, body: object, signal: AbortSignal, headers: HeadersInit = {}) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers },
    body: JSON.stringify({ ...body, stream: true }),
    signal,
  });
  if (!res.ok || !res.body) throw new Error(`${url} → ${res.status}`);
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buf += dec.decode(value, { stream: true });
    const lines = buf.split('\n');
    buf = lines.pop() || '';
    for (const line of lines) {
      if (!line.startsWith('data: ')) continue;
      const data = line.slice(6).trim();
      if (data === '[DONE]') return;
      try {
        const j = JSON.parse(data);
        if (j.error) throw new Error(j.error.message || 'stream error');
        const delta = j.choices?.[0]?.delta?.content;
        if (delta) yield { delta: delta as string };
      } catch (e) {
        if (e instanceof SyntaxError) continue;
        throw e;
      }
    }
  }
}

/** Igris's voice from the local server (deep neural voice + metallic effect). */
async function igrisSpeech(text: string, signal?: AbortSignal, voice?: string): Promise<Blob> {
  const r = await fetch(hub() + '/v1/igris/speak', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ text: text.slice(0, 1500), voice: voice || undefined }),
    signal,
  });
  if (!r.ok) {
    let detail = '';
    try {
      const body = await r.json();
      detail = typeof body.detail === 'string' ? body.detail : '';
    } catch {
      /* keep status fallback */
    }
    throw new Error(detail || `voice ${r.status}`);
  }
  return r.blob();
}

function pickBrowserVoice(name: string): SpeechSynthesisVoice | undefined {
  const voices = speechSynthesis.getVoices();
  if (name) return voices.find((v) => v.name === name);
  // Edge ships natural neural voices; prefer a British male, then any en-GB.
  return (
    voices.find((v) => /Ryan.*Natural|Thomas.*Natural/i.test(v.name)) ||
    voices.find((v) => /en-GB/i.test(v.lang) && /Natural/i.test(v.name)) ||
    voices.find((v) => /George|Ryan/i.test(v.name)) ||
    voices.find((v) => /en-GB/i.test(v.lang)) ||
    voices.find((v) => /^en/i.test(v.lang))
  );
}

export function IgrisPage() {
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const settingsRef = useRef(settings);
  settingsRef.current = settings;
  const [previewing, setPreviewing] = useState(false);
  const [previewNote, setPreviewNote] = useState('');
  const previewAbortRef = useRef<AbortController | null>(null);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const [catalog, setCatalog] = useState<VoiceCatalog | null>(null);
  const [catalogNote, setCatalogNote] = useState('');
  const [catalogBusy, setCatalogBusy] = useState(false);
  const refreshCatalog = useCallback(async (): Promise<VoiceCatalog | null> => {
    try {
      const r = await fetch(`${hub()}/v1/igris/voice-catalog`, { headers: authHeaders() });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const data = (await r.json()) as VoiceCatalog;
      if (!Array.isArray(data?.packs)) return null;
      setCatalog(data);
      return data;
    } catch {
      return null;
    }
  }, []);
  useEffect(() => {
    let cancelled = false;
    let timer = 0;
    const load = async (attempt: number) => {
      if (cancelled) return;
      const data = await refreshCatalog();
      if (!data && attempt < 30) timer = window.setTimeout(() => void load(attempt + 1), 1500);
    };
    void load(0);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [refreshCatalog]);
  useEffect(() => {
    if (!catalog?.downloading) return;
    const id = window.setInterval(() => void refreshCatalog(), 2000);
    return () => window.clearInterval(id);
  }, [catalog?.downloading, refreshCatalog]);
  useEffect(() => {
    // Keep the desktop app's voice in sync with the HUD's selected engine/voice.
    if (onPhone()) return;
    const payload = JSON.stringify({
      engine: settings.engine === 'browser' ? 'igris' : settings.engine,
      igris_voice: settings.igrisVoice,
      kokoro_voice: settings.kokoroVoice,
      speed: settings.rate,
      language: settings.lang,
      call_me: settings.callMe,
      reply_style: settings.replyStyle,
      stt_accuracy: settings.sttAccuracy,
    });
    let cancelled = false;
    let timer = 0;
    const send = async (attempt: number) => {
      if (cancelled) return;
      try {
        const r = await fetch(`${hub()}/v1/igris/voice-preference`, {
          method: 'POST',
          headers: authHeaders({ 'Content-Type': 'application/json' }),
          body: payload,
        });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
      } catch {
        if (!cancelled && attempt < 30) {
          timer = window.setTimeout(() => void send(attempt + 1), 1500);
        }
      }
    };
    timer = window.setTimeout(() => void send(0), 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [settings.engine, settings.igrisVoice, settings.kokoroVoice, settings.rate, settings.lang, settings.callMe, settings.replyStyle, settings.sttAccuracy]);
  const [showSettings, setShowSettings] = useState(() => new URLSearchParams(window.location.search).has('settings'));
  const [settingsTab, setSettingsTab] = useState<'general' | 'models'>('general');
  const [exiting, setExiting] = useState(false);
  const [exitMsg, setExitMsg] = useState('');
  const [hudClosed, setHudClosed] = useState(false);
  const [sheet, setSheet] = useState<'log' | 'sys' | null>(null);
  const [rightTab, setRightTab] = useState<RightTab>('missions');
  const sheetHover = useRef<number | null>(null);
  const previewSheet = useCallback((which: 'log' | 'sys') => {
    if (sheetHover.current) window.clearTimeout(sheetHover.current);
    sheetHover.current = window.setTimeout(() => {
      if (which === 'sys') setRightTab('system');
      setSheet((cur) => cur ?? which);
    }, 380);
  }, []);
  const cancelSheetPreview = useCallback(() => {
    if (sheetHover.current) {
      window.clearTimeout(sheetHover.current);
      sheetHover.current = null;
    }
  }, []);
  useEffect(
    () => () => {
      if (sheetHover.current) window.clearTimeout(sheetHover.current);
    },
    [],
  );
  // First run: the setup tour (step VOICE records the owner's voice). null = closed.
  const [tour, setTour] = useState<number | null>(() =>
    // The tour is about the PC (and records your voice in the browser): not on the phone.
    onPhone() || localStorage.getItem('igris.toured') ? null : 0,
  );
  const tourRef = useRef(tour);
  const voiceSetupSeen = useRef(-1); // -1: not polled yet
  // Vision mode: the webcam fills the screen and each question carries one frame.
  const [vision, setVision] = useState(false);
  // Talon mode: Igris drives the PC; the server owns it, so this only mirrors and switches it.
  const [pilot, setPilot] = useState('');
  const pilotRef = useRef('');
  pilotRef.current = pilot;
  const pilotSeq = useRef(0); // invalidates stale /events replies around a toggle
  const pilotBusy = useRef(false); // one toggle request at a time (no double-click flip-flop)
  const pilotMicTried = useRef(false);
  const visionRef = useRef(false);
  visionRef.current = vision;
  const [visionFloat, setVisionFloat] = useState<'none' | 'pip' | 'page' | 'app'>('none');
  const visionMini = useRef<(() => void) | null>(null);
  useEffect(() => {
    // the desktop app floats its window small and on top while vision is minimized
    if (IN_APP)
      void fetch(`${hub()}/v1/igris/vision?on=${vision}&mini=${vision && visionFloat === 'app'}`, {
        method: 'POST',
        headers: authHeaders(),
      }).catch(() => undefined);
  }, [vision, visionFloat]);
  const visionSeen = useRef(-1);
  const voiceSeen = useRef(-1);
  const pollRef = useRef<(() => void) | null>(null);
  const micCtl = useRef<{ stop: () => void; start: () => Promise<void> | void }>({ stop: () => {}, start: () => {} });
  tourRef.current = tour;
  const closeTour = useCallback(() => {
    localStorage.setItem('igris.toured', '1');
    setTour(null);
  }, []);
  type Action = { ts: number; channel: string; tool: string; args: string; result: string };
  const [actions, setActions] = useState<Action[] | null>(null);
  const openActions = useCallback(() => {
    setActions([]);
    fetch(hub() + '/v1/igris/actions?limit=150', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : { actions: [] }))
      .then((d) => setActions(d.actions))
      .catch(() => setActions([]));
  }, []);

  const [phase, setPhase] = useState<Phase>('idle');
  type ToolChip = { id: string; name: string; running: boolean; at: number };
  const [toolChips, setToolChips] = useState<ToolChip[]>([]);
  const toolChipSeq = useRef(0);
  useEffect(() => {
    const id = window.setInterval(() => {
      setToolChips((c) => (c.length ? c.filter((x) => x.running || Date.now() - x.at < 4500) : c));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);
  const [temporary, setTemporary] = useState(false);
  const temporaryRef = useRef(false);
  const [log, setLog] = useState<Line[]>([]);
  const seenHistoryRef = useRef<Set<string>>(new Set());
  const rememberHistory = useCallback((entries: HistoryEntry[]) => {
    for (const e of entries) seenHistoryRef.current.add(e.id);
  }, []);
  // Phone app: 'synced' = the PC answers (its brain, voice, history); else 'standalone'.
  const [link, setLinkState] = useState<'pc' | 'synced' | 'standalone'>(onPhone() ? 'standalone' : 'pc');
  const [phoneLink, setPhoneLink] = useState<PhoneLink>(loadLink);
  const [pairing, setPairing] = useState<{ key: string; address: string | null } | null>(null);
  const relink = useCallback(async () => {
    const ok = await checkLink();
    if (onPhone()) setLinkState(ok ? 'synced' : 'standalone');
    // Shared chat: show where you left off (on the PC or the phone), and remember it.
    const past = await fetchHistory(60);
    if (temporaryRef.current) return;
    rememberHistory(past);
    setLog((l) => (l.length ? l : past.map((e) => ({ role: e.role, text: e.text, meta: e.from === 'phone' ? 'phone' : undefined }))));
    const fresh = Number(localStorage.getItem(FRESH_KEY) || 0); // "new conversation"
    if (!historyRef.current.length)
      historyRef.current = past.filter((e) => e.ts > fresh).slice(-10).map((e) => ({ role: e.role === 'igris' ? 'assistant' : 'user', content: e.text }));
  }, [rememberHistory]);
  useEffect(() => {
    void relink();
    if (!onPhone()) return;
    const id = setInterval(() => void checkLink().then((ok) => setLinkState(ok ? 'synced' : 'standalone')), 15000);
    return () => clearInterval(id);
  }, [relink]);
  useEffect(() => {
    // Pick up turns spoken to the desktop app/tray while the HUD is open.
    if (onPhone()) return;
    let cancelled = false;
    const sync = async () => {
      const past = await fetchHistory(60);
      if (cancelled || temporaryRef.current) return;
      const fresh = past.filter((e) => !seenHistoryRef.current.has(e.id));
      if (!fresh.length) return;
      rememberHistory(fresh);
      setLog((l) => [
        ...l.slice(-200),
        ...fresh.map((e) => ({ role: e.role, text: e.text, meta: e.from === 'phone' ? 'phone' : undefined })),
      ]);
      historyRef.current.push(
        ...fresh.map((e) => ({ role: e.role === 'igris' ? 'assistant' : 'user', content: e.text })),
      );
    };
    const id = window.setInterval(() => {
      if (!document.hidden) void sync();
    }, 2000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [rememberHistory]);
  const [draft, setDraft] = useState('');
  const [composerOpen, setComposerOpen] = useState(false);
  const paletteDialog = useRef<HTMLDialogElement>(null);
  const lastPalette = useRef(0);
  const activePalette = useRef(0);
  const openPalette = useCallback((token = 0) => {
    activePalette.current = token;
    setPaletteQuery('');
    setPaletteOpen(true);
    paletteDialog.current?.querySelector('input')?.focus();
  }, []);
  const dismissPalette = (completed = false) => {
    const token = activePalette.current;
    activePalette.current = 0;
    setPaletteOpen(false);
    if (token) void fetch(`${hub()}/v1/igris/palette?cancel=${token}&completed=${completed}`, {
      method: 'POST', headers: { ...authHeaders(), 'Content-Type': 'application/json' }, body: '{}',
    }).catch(() => undefined);
  };
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState('');
  const composerRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (composerOpen) composerRef.current?.focus();
  }, [composerOpen]);
  // Owner lock: when on, only this window can change or restart Igris.
  const [locked, setLocked] = useState(() => !!localStorage.getItem('igris.owner'));
  const toggleOwner = useCallback((on: boolean) => {
    if (on) {
      void fetch(hub() + '/v1/igris/owner', { method: 'POST', headers: authHeaders() })
        .then((r) => r.json())
        .then((d) => {
          if (d.key) localStorage.setItem('igris.owner', d.key);
          setLocked(true);
        })
        .catch(() => undefined);
    } else {
      void fetch(hub() + '/v1/igris/owner', { method: 'DELETE', headers: authHeaders() })
        .then(() => {
          localStorage.removeItem('igris.owner');
          setLocked(false);
        })
        .catch(() => undefined);
    }
  }, []);
  type Finding = { severity: string; title: string; target: string; detail: string };
  type Bounty = { active: string | null; recent?: boolean; in_scope?: string[]; counts?: Record<string, number>; findings?: Finding[] };
  const [bounty, setBounty] = useState<Bounty>({ active: null });

  // Active bug-bounty session + findings, refreshed often (they grow during recon).
  useEffect(() => {
    const load = () =>
      fetch(hub() + '/v1/igris/bugbounty', { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setBounty(d))
        .catch(() => undefined);
    load();
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, []);

  // Live machine + brain stats for the System card; CPU history drives its sparkline.
  type Stats = {
    cpu: number; ram_used: number; ram_total: number; model: string; reply_ms: number; uptime_s: number;
    gpu?: { name: string; util: number; vram_used: number; vram_total: number };
    test?: { state: string; done: number; total: number; section: string; at: number; end?: number; took?: number;
      checks?: { name: string; ok: boolean; section: string }[] } | null;
    activity?: string;
    actions?: { ts: number; tool: string; args: string; result: string }[];
    health?: { score: number; at: number; items: { name: string; score: number; detail: string }[] } | null;
  };
  const [stats, setStats] = useState<Stats | null>(null);
  const [cpuHist, setCpuHist] = useState<number[]>([]);
  useEffect(() => {
    const load = () =>
      fetch(hub() + '/v1/igris/stats', { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d: Stats | null) => {
          if (!d) return;
          setStats(d);
          setCpuHist((h) => [...h, d.cpu].slice(-40));
        })
        .catch(() => undefined);
    load();
    const id = setInterval(load, 2500);
    return () => clearInterval(id);
  }, []);

  const [now, setNow] = useState(() => new Date());
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [mics, setMics] = useState<{ id: string; label: string }[]>([]);
  const [micsLoaded, setMicsLoaded] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const phaseRef = useRef<Phase>('idle');
  const levelRef = useRef(0);
  // What the orb reacts to beyond the phase: effort and tools from the brain's
  // status frames, and one-off beats (performance.now() times).
  const orbRef = useRef({ effort: 'easy' as Effort, tools: 0, wakeAt: -Infinity, doneAt: -Infinity, errorAt: -Infinity });
  const orbBeat = useCallback((beat: 'wakeAt' | 'doneAt' | 'errorAt') => {
    orbRef.current[beat] = performance.now();
  }, []);

  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const phoneEarsRef = useRef(false); // Android: mic on (the phone's own recognizer)
  const resumeRef = useRef<() => void>(() => {});
  const micAnalyserRef = useRef<AnalyserNode | null>(null);
  const pcmRef = useRef<Ring | null>(null); // the last 20 s of mic audio, for the voice check
  const outAnalyserRef = useRef<AnalyserNode | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const vadRef = useRef({ floor: 0.01, aboveSince: 0, belowSince: 0, speech: false, speechStart: 0, recStart: 0 });

  const abortRef = useRef<AbortController | null>(null);
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);
  const historyRef = useRef<Array<{ role: string; content: string }>>([]);
  const replyRef = useRef(''); // the reply so far, kept if a new question cuts it off
  const runIdRef = useRef(0);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recogRef = useRef<any>(null);
  const heardRef = useRef<(said: string) => void>(() => {});
  const awakeRef = useRef(0); // follow-ups skip the wake word until this time
  const spokenRef = useRef(''); // reply currently being spoken (echo filter)
  const spokeAtRef = useRef(0); // when Igris last finished speaking
  const saidRef = useRef<{ at: number; text: string }[]>([]); // everything said in the last 20 s
  /** Igris just finished (or was cut off): remember the words, like the desktop app does. */
  const markSpoke = () => {
    spokeAtRef.current = Date.now();
    saidRef.current = [...saidRef.current.filter((x) => Date.now() - x.at < 20000), { at: Date.now(), text: spokenRef.current }];
  };
  const netErrRef = useRef(0); // consecutive "network" errors from the recognizer
  const bargeRef = useRef<() => void>(() => {}); // stop speaking + listen (set below)
  const [awakeUntil, setAwakeUntil] = useState(0);
  const [heardLive, setHeardLive] = useState('');

  const exitIgris = async () => {
    if (exiting) return;
    setExiting(true);
    setExitMsg('');
    try {
      const r = await fetch(`${hub()}/v1/igris/quit`, {
        method: 'POST',
        headers: authHeaders(),
      });
      const d = (await r.json().catch(() => null)) as { quitting?: boolean; desktop?: boolean; detail?: string } | null;
      if (!r.ok) throw new Error(d?.detail || `Exit failed (${r.status})`);
      setExitMsg('Closing Igris...');
      // The desktop app closes the Edge window itself; try here too for a browser HUD.
      window.setTimeout(() => {
        try {
          window.close();
        } catch {
          /* browser keeps the tab open */
        }
      }, 180);
      if (d && d.desktop === false) setExitMsg('Igris is shutting down. You can close this tab once it stops.');
    } catch (e) {
      setExiting(false);
      setExitMsg(`Could not exit: ${(e as Error)?.message || e}`);
    }
  };

  const update = (patch: Partial<Settings>) =>
    setSettings((s) => {
      const next = { ...s, ...patch };
      try {
        localStorage.setItem('igris.settings', JSON.stringify(next));
      } catch {
        /* private mode: settings just don't persist */
      }
      return next;
    });
  const enabledVoiceIds = catalog
    ? new Set(catalog.packs.filter((p) => p.enabled).flatMap((p) => p.voices.map((v) => v.id)))
    : null;
  const availableIgrisVoices = IGRIS_VOICES.filter(([id]) => !enabledVoiceIds || enabledVoiceIds.has(id) || id === settings.igrisVoice);
  const availableKokoroVoices = KOKORO_VOICES.filter(([id]) => !enabledVoiceIds || enabledVoiceIds.has(id) || id === settings.kokoroVoice);
  const toggleVoicePack = async (packId: string) => {
    if (!catalog || catalogBusy) return;
    const next = catalog.enabled.includes(packId)
      ? catalog.enabled.filter((id) => id !== packId)
      : [...catalog.enabled, packId];
    if (!next.length) {
      setCatalogNote('Keep at least one voice pack enabled.');
      return;
    }
    setCatalogBusy(true);
    setCatalogNote('');
    try {
      const r = await fetch(`${hub()}/v1/igris/voice-catalog`, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ packs: next }),
      });
      const data = (await r.json().catch(() => null)) as (VoiceCatalog & { detail?: string }) | null;
      if (!r.ok || !data?.packs) throw new Error(data?.detail || `HTTP ${r.status}`);
      setCatalog(data);
      const enabled = new Set(data.packs.filter((p) => p.enabled).flatMap((p) => p.voices.map((v) => v.id)));
      const cur = settingsRef.current;
      if (cur.engine === 'kokoro' && !enabled.has(cur.kokoroVoice)) {
        const first = KOKORO_VOICES.find(([id]) => enabled.has(id));
        if (first) update({ kokoroVoice: first[0], lang: languageForVoice(first[0]) });
      } else if (cur.engine === 'igris' && !enabled.has(cur.igrisVoice)) {
        const first = IGRIS_VOICES.find(([id]) => enabled.has(id));
        if (first) update({ igrisVoice: first[0], lang: languageForVoice(first[0]) });
      }
    } catch (e) {
      setCatalogNote(`Could not update voices: ${(e as Error)?.message || e}`);
    } finally {
      setCatalogBusy(false);
    }
  };
  const changeEngine = (engine: Settings['engine']) => {
    if (engine === 'kokoro') {
      const enabled = enabledVoiceIds;
      if (enabled && !enabled.has(settings.kokoroVoice)) {
        const first = KOKORO_VOICES.find(([id]) => enabled.has(id));
        if (!first) {
          setCatalogNote('Enable a voice pack with Kokoro voices below to use the local engine.');
          return;
        }
        update({ engine: 'kokoro', kokoroVoice: first[0], lang: languageForVoice(first[0]) });
        return;
      }
    } else if (engine === 'igris') {
      const enabled = enabledVoiceIds;
      if (enabled && !enabled.has(settings.igrisVoice)) {
        const first = IGRIS_VOICES.find(([id]) => enabled.has(id));
        if (first) {
          update({ engine: 'igris', igrisVoice: first[0], lang: languageForVoice(first[0]) });
          return;
        }
      }
    }
    update({ engine });
  };

  // Igris's look (orb or humanoid) is saved on the server, so a voice command, this panel and the
  // Settings page agree. It is kept apart from the orb settings: switching must not restart the mic loop.
  const [look, setLookState] = useState<Look>('orb');
  const lookRef = useRef<Look>('orb');
  lookRef.current = look;
  const setLook = (v: Look) => {
    setLookState(v);
    fetch(`${hub()}/v1/igris/sentinel?on=${v === 'humanoid'}`, { method: 'POST', headers: authHeaders() }).catch(() => undefined);
  };

  // The humanoid follows this window's voice, or the desktop app's wake-word voice when this window is idle.
  // It runs from the other local host name, so the browser gives it its own process: its heavy start-up
  // and rendering never stall this window.
  const humanoidRef = useRef<HTMLIFrameElement>(null);
  // Phone: same origin is fine (the sandbox already gives the frame an opaque origin).
  const humanoidOrigin = onPhone() ? '' : `${location.protocol}//${location.hostname === 'localhost' ? '127.0.0.1' : 'localhost'}:${location.port}`;
  useEffect(() => {
    if (look !== 'humanoid') return;
    const DESKTOP: Record<string, string> = { hearing: 'listening', follow: 'listening', thinking: 'thinking', speaking: 'speaking' };
    let desktop = 'idle';
    let sent = '';
    let sentTheme = '';
    let sentAt = 0;
    const push = (force = false) => {
      const p = phaseRef.current;
      const state = p !== 'idle' ? p : desktop;
      const theme = settingsRef.current.accent;
      const now = Date.now();
      if (state !== sent || theme !== sentTheme || force || now - sentAt > 1500) {
        sent = state;
        sentTheme = theme;
        sentAt = now;
        // Sandboxed frame: it re-checks the sender origin and only applies state + theme name.
        humanoidRef.current?.contentWindow?.postMessage({ state, theme }, '*');
      }
    };
    const fast = setInterval(push, 150);
    const slow = setInterval(() => {
      fetch(hub() + '/v1/igris/presence', { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => { desktop = DESKTOP[d?.state] ?? 'idle'; push(true); })
        .catch(() => undefined);
    }, 700);
    return () => { clearInterval(fast); clearInterval(slow); };
  }, [look, humanoidOrigin]);
  const go = useCallback((p: Phase) => {
    phaseRef.current = p;
    setPhase(p);
  }, []);

  const say = useCallback((line: Line) => setLog((l) => [...l.slice(-60), line]), []);

  // ---------------------------------------------------------------- recording
  const startRecorder = useCallback(() => {
    const stream = streamRef.current;
    if (!stream) return;
    const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : '';
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    chunksRef.current = [];
    rec.ondataavailable = (e) => e.data.size && chunksRef.current.push(e.data);
    rec.start();
    recorderRef.current = rec;
    Object.assign(vadRef.current, { speech: false, aboveSince: 0, belowSince: 0, recStart: performance.now() });
  }, []);

  const stopRecorder = useCallback(
    () =>
      new Promise<Blob | null>((resolve) => {
        recogRef.current?.abort();
        recogRef.current = null;
        const rec = recorderRef.current;
        recorderRef.current = null;
        if (!rec || rec.state === 'inactive') return resolve(null);
        rec.onstop = () => resolve(new Blob(chunksRef.current, { type: rec.mimeType || 'audio/webm' }));
        rec.stop();
      }),
    [],
  );

  /**
   * True when *heard* is most likely Igris's own voice coming back through
   * the mic: it overlaps the reply being spoken (or just spoken).
   * ponytail: word-overlap heuristic; headphones avoid echo entirely.
   */
  const isEcho = useCallback((heard: string): boolean => {
    const recent = phaseRef.current === 'speaking' || phaseRef.current === 'thinking' || Date.now() - spokeAtRef.current < 1500;
    if (!recent) {
      // Later on, only a clear repeat of what Igris said in the last 20 s is echo.
      return isPastEcho(heard, saidRef.current.filter((x) => Date.now() - x.at < 20000).map((x) => x.text));
    }
    // After Igris stops, a short answer like "send"/"cancel" is the user,
    // even though the draft read-back contains those words.
    if (phaseRef.current === 'listening' && /^\s*(send|yes|yeah|ok|cancel|no|nope|haan|nahi|stop)\b/i.test(heard)) return false;
    const reply: string[] = spokenRef.current.toLowerCase().match(/[a-z0-9']+/g) ?? [];
    const all: string[] = heard.toLowerCase().match(/[a-z0-9']+/g) ?? [];
    // Ignore little words ("the", "to", "it") that match any reply.
    const words = all.filter((w) => w.length > 3);
    if (!words.length) return all.length > 0 && all.every((w) => reply.includes(w));
    if (!reply.length) return false;
    // Loose match: recognizers mishear our own voice ("Draft saved" -> "Draft
    // safe"), so a word counts if a reply word shares its first 4 letters.
    const inReply = (w: string) => reply.some((r) => r === w || (w.length >= 4 && r.startsWith(w.slice(0, 4))));
    return words.filter(inReply).length / words.length >= 0.5;
  }, []);

  /**
   * Cut Igris's own words out of what was heard, keeping the user's. isEcho
   * judges the whole utterance, so when you talk over the tail of a reply the
   * mix ("…I said bug bounty. Could you please repeat the request…") slips
   * through. Any run of 3+ words that also runs in the reply is echo.
   */
  const stripEcho = useCallback((heard: string): string => {
    const recent = phaseRef.current === 'speaking' || phaseRef.current === 'thinking' || Date.now() - spokeAtRef.current < 4000;
    if (!recent) return heard;
    const norm = (w: string) => w.toLowerCase().replace(/[^a-z0-9']/g, '');
    const reply = (spokenRef.current.match(/\S+/g) ?? []).map(norm).filter(Boolean);
    const toks = heard.match(/\S+/g) ?? [];
    const words = toks.map(norm);
    const same = (a: string, b: string) => a === b || (a.length >= 4 && b.startsWith(a.slice(0, 4)));
    const cut = new Array(toks.length).fill(false);
    for (let i = 0; i < toks.length; i++) {
      for (let j = 0; j < reply.length; j++) {
        let k = 0;
        while (i + k < toks.length && j + k < reply.length && same(words[i + k], reply[j + k])) k++;
        if (k >= 3) for (let n = i; n < i + k; n++) cut[n] = true;
      }
    }
    return toks.filter((_, n) => !cut[n]).join(' ');
  }, []);

  /**
   * Always-on browser speech recognition (Edge: Azure, Chrome: Google): one
   * continuous session for as long as the mic is on, also while Igris talks.
   * Words accumulate until you pause for `pauseMs`, so a short breath mid-
   * sentence doesn't cut you off. Returns false when unsupported (→ Whisper).
   */
  const startRecognition = useCallback((): boolean => {
    if (recogRef.current) return true; // already listening
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const w = window as any;
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SR) return false;
    const r = new SR();
    r.lang = settingsRef.current.lang;
    r.interimResults = true;
    r.continuous = true;
    let final = '';
    let interim = '';
    let failed = false;
    let retryMs = 0;
    let timer: number | undefined;
    let uttFrom = -1; // where this sentence starts in the mic ring buffer
    const commit = () => {
      timer = undefined;
      const said = stripEcho(`${final} ${interim}`.replace(/\s+/g, ' ').trim());
      final = '';
      interim = '';
      setHeardLive('');
      const ring = pcmRef.current;
      const from = uttFrom;
      uttFrom = -1;
      if (!said || isEcho(said)) return;
      if (!ring || from < 0 || tooShortToJudge(said)) return heardRef.current(said);
      // Only the owner's voice gets answered (a no-op until a voice is learned).
      const to = ring.pos - ring.rate * (settingsRef.current.pauseMs / 1000 - 0.3);
      void isOwnerVoice(ring, from, to).then((ok) =>
        ok ? heardRef.current(said) : setLog((l) => [...l, { role: 'system', text: `Ignored “${said}” (not your voice).` }]),
      );
    };
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    r.onresult = (e: any) => {
      const ring = pcmRef.current;
      // results arrive ~1 s after you start talking: start the clip that much earlier
      if (uttFrom < 0 && ring) uttFrom = Math.max(0, ring.pos - ring.rate);
      interim = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) final += ` ${t}`;
        else interim += t;
      }
      const live = `${final} ${interim}`.replace(/\s+/g, ' ').trim();
      if (isEcho(live)) {
        final = '';
        interim = '';
        uttFrom = -1;
        return;
      }
      netErrRef.current = 0;
      setHeardLive(live);
      // Barge-in: stop Igris when you talk over it, not after your sentence ends:
      // "stop"/"wait", or 3+ words that are mostly not its own (its voice, misheard,
      // or the desktop app talking, used to cut it off mid-sentence).
      const p = phaseRef.current;
      if ((p === 'speaking' || p === 'thinking') && settingsRef.current.bargeIn) {
        if (STOP_WORDS.test(live) || isBargeIn(live, spokenRef.current)) bargeRef.current();
      }
      window.clearTimeout(timer);
      timer = window.setTimeout(commit, settingsRef.current.pauseMs);
    };
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    r.onerror = (e: any) => {
      console.warn('[igris] speech recognition error:', e.error, e.message);
      if (!['no-speech', 'aborted'].includes(e.error)) {
        setLog((l) => [...l, { role: 'system', text: `Speech recognition: ${e.error}${e.message ? ` (${e.message})` : ''}` }]);
      }
      if (e.error === 'network' && ++netErrRef.current < 2) {
        retryMs = 1000; // one retry for an internet blip; then local Whisper
        return;
      }
      if (['not-allowed', 'service-not-allowed', 'network', 'language-not-supported'].includes(e.error)) {
        failed = true;
        setLog((l) => [...l, { role: 'system', text: `Browser speech recognition unavailable (${e.error}); using local Whisper.` }]);
        setSettings((s) => {
          const next = { ...s, ears: 'whisper' as const };
          try {
            localStorage.setItem('igris.settings', JSON.stringify(next));
          } catch {
            /* private mode */
          }
          return next;
        });
        settingsRef.current = { ...settingsRef.current, ears: 'whisper' };
      }
    };
    r.onend = () => {
      if (recogRef.current === r) recogRef.current = null;
      if (!streamRef.current) {
        window.clearTimeout(timer);
        setHeardLive('');
        return;
      }
      if (failed) {
        if (phaseRef.current === 'listening') startRecorder();
        return;
      }
      // Browsers end even "continuous" sessions now and then: restart right
      // away. Words already heard stay pending; the pause timer still fires.
      window.setTimeout(() => startRecognitionRef.current(), retryMs);
      retryMs = 0;
    };
    r.onstart = () => console.info('[igris] speech recognition listening', r.lang);
    try {
      r.start();
    } catch (e) {
      console.warn('[igris] speech recognition failed to start:', e);
      return false;
    }
    recogRef.current = r;
    return true;
  }, [isEcho, stripEcho, startRecorder]);
  const startRecognitionRef = useRef(startRecognition);
  startRecognitionRef.current = startRecognition;

  /** Back to listening if the mic is live, else standby. */
  const resume = useCallback(() => {
    if (onPhone()) {
      // Android: the phone's recognizer, one sentence at a time, while the mic is on.
      if (!phoneEarsRef.current) return go('idle');
      go('listening');
      void listenOnce(settingsRef.current.lang).then(
        (said) => {
          if (!phoneEarsRef.current || phaseRef.current !== 'listening') return;
          if (said) heardRef.current(said);
          else resumeRef.current();
        },
        (e) => {
          phoneEarsRef.current = false;
          go('idle');
          setLog((l) => [...l, { role: 'system', text: `Microphone: ${(e as Error)?.message ?? e}` }]);
        },
      );
      return;
    }
    if (!streamRef.current) return go('idle');
    go('listening');
    if (settingsRef.current.ears === 'whisper' || !startRecognition()) startRecorder();
  }, [go, startRecognition, startRecorder]);
  resumeRef.current = resume;

  // ----------------------------------------------------------------- speaking
  const playKokoro = useCallback(async (blob: Blob, runId: number) => {
    const ctx = ctxRef.current ?? new AudioContext();
    ctxRef.current = ctx;
    if (!outAnalyserRef.current) {
      const out = ctx.createAnalyser();
      out.fftSize = 1024;
      out.connect(ctx.destination);
      outAnalyserRef.current = out;
    }
    const buf = await ctx.decodeAudioData(await blob.arrayBuffer());
    if (runId !== runIdRef.current) return;
    await new Promise<void>((resolve) => {
      const src = ctx.createBufferSource();
      src.buffer = buf;
      src.connect(outAnalyserRef.current!);
      src.onended = () => resolve();
      sourceRef.current = src;
      src.start();
    });
    sourceRef.current = null;
  }, []);

  const playBrowser = useCallback(
    (text: string, runId: number) =>
      new Promise<void>((resolve) => {
        if (runId !== runIdRef.current) return resolve();
        const s = settingsRef.current;
        // Hindi needs a Hindi voice: an English one mangles it
        const hindi = /[\u0900-\u097f]/.test(text);
        // Android's WebView has no speechSynthesis: the phone's own voice instead.
        if (onPhone()) return void speakNative(text, hindi ? 'hi-IN' : s.lang).catch(() => undefined).then(resolve);
        const u = new SpeechSynthesisUtterance(text);
        const v = hindi ? speechSynthesis.getVoices().find((x) => x.lang === 'hi-IN') : pickBrowserVoice(s.browserVoice);
        if (v) u.voice = v;
        if (hindi) u.lang = 'hi-IN';
        u.rate = s.rate;
        u.onend = u.onerror = () => resolve();
        speechSynthesis.speak(u);
      }),
    [],
  );

  const interrupt = useCallback(() => {
    runIdRef.current++;
    orbRef.current.tools = 0;
    orbRef.current.effort = 'easy';
    markSpoke(); // keep filtering echo of the cut-off reply
    abortRef.current?.abort();
    abortRef.current = null;
    if (onPhone()) stopNative();
    else speechSynthesis.cancel();
    try {
      sourceRef.current?.stop();
    } catch {
      /* already stopped */
    }
    sourceRef.current = null;
  }, []);

  // ------------------------------------------------------------- conversation
  const respond = useCallback(
    async (text: string) => {
      const runId = ++runIdRef.current;
      const abort = new AbortController();
      abortRef.current = abort;
      const s = settingsRef.current;
      orbRef.current.effort = 'easy';
      orbRef.current.tools = 0;
      go('thinking');
      say({ role: 'user', text });
      if (LEARN_VOICE.test(text)) setTour(VOICE);

      if (NEW_CHAT.test(text)) {
        historyRef.current = [];
        replyRef.current = '';
        if (!temporaryRef.current) localStorage.setItem(FRESH_KEY, String(Date.now() / 1000));
        say({ role: 'igris', text: 'Fresh start.' });
        abortRef.current = null;
        return resume();
      }
      // The last reply was cut off by this question: keep what it said, so the model
      // knows that turn happened (otherwise it redoes old requests).
      const h = historyRef.current;
      if (h.length && h[h.length - 1].role === 'user')
        h.push({ role: 'assistant', content: `${replyRef.current} (cut off: the user spoke again)`.trim() });
      replyRef.current = '';
      historyRef.current.push({ role: 'user', content: text });
      // A worked example pins the persona harder than the system prompt alone:
      // Nemotron otherwise falls back to "I'm a model trained by NVIDIA".
      const persona = [
        { role: 'user', content: 'Who are you, and are you Nemotron or made by NVIDIA?' },
        { role: 'assistant', content: `I am Igris, ${s.callMe || 'sir'}, an Artificial Intelligence created by your creator.` },
      ];
      const messages = [{ role: 'system', content: systemPrompt(s) }, ...persona, ...historyRef.current.slice(-HISTORY_LIMIT)];

      // Sentences are voiced as soon as they complete, in order, so speech
      // starts long before the whole reply has been generated.
      let playing: Promise<void> = Promise.resolve();
      // Phone away from the PC: no PC voice, so Android's own (playBrowser -> native).
      const engine = isSynced() ? s.engine : 'browser';
      const speak = (sentence: string) => {
        const clean = cleanForSpeech(sentence, s.creator);
        if (!/[a-z0-9\u0900-\u097f]/i.test(clean)) return; // Hindi-only sentences are speech too
        const audio =
          engine === 'kokoro'
            ? synthesizeSpeech(clean, { voiceId: s.kokoroVoice, speed: s.rate, signal: abort.signal }).catch(() => null)
            : engine === 'igris'
              ? igrisSpeech(clean, abort.signal, s.igrisVoice).catch(() => null)
              : null;
        playing = playing.then(async () => {
          if (runId !== runIdRef.current) return;
          const blob = await audio;
          if (runId !== runIdRef.current) return;
          if (phaseRef.current !== 'speaking') go('speaking');
          if (engine !== 'browser' && blob) await playKokoro(blob, runId);
          else await playBrowser(clean, runId);
        });
      };

      const body = { model: s.model, messages, temperature: 0.6, max_tokens: s.replyStyle === 'short' ? 300 : 900 };
      const link = loadLink();
      const routes: Array<[string, object, HeadersInit]> = !isSynced()
        ? // Standalone phone: the user's own cloud key, straight from the phone.
          [[`${link.cloudBase.replace(/\/+$/, '')}/chat/completions`, { ...body, model: link.cloudModel }, { Authorization: `Bearer ${link.cloudKey}` }]]
        : onPhone()
          ? [[`${hub()}/v1/chat/completions`, { ...body, model: LOCAL_MODEL }, authHeaders()]] // /omni is the PC's dev proxy only
          : s.model === LOCAL_MODEL
          ? [['/v1/chat/completions', body, authHeaders()]]
          : [
              // reasoning_effort none: Nemotron otherwise "thinks" silently first
              // (~1.7s vs 0.6s to first word); every combo model accepts it.
              ['/omni/v1/chat/completions', { ...body, reasoning_effort: 'none' }, {}],
              // ponytail: local fallback only if the cloud fails before the first token.
              ['/v1/chat/completions', { ...body, model: LOCAL_MODEL }, authHeaders()],
            ];

      if (!isSynced() && !link.cloudKey) {
        historyRef.current.pop();
        say({ role: 'system', text: 'Not linked to your PC, and no cloud key yet: add one in Settings > Phone.' });
        abortRef.current = null;
        return resume();
      }

      let full = '';
      let pending = '';
      let silentTalon = false;
      say({ role: 'igris', text: '' });
      // Show and voice text as it arrives, one finished sentence at a time.
      const feed = (delta: string) => {
        full += delta;
        pending += delta;
        const shown = cleanForSpeech(full, s.creator);
        spokenRef.current = shown;
        replyRef.current = cleanForSpeech(full);
        setLog((l) => [...l.slice(0, -1), { role: 'igris', text: shown }]);
        let m: RegExpMatchArray | null;
        while ((m = pending.match(/^([\s\S]*?[.!?…।])(\s+)/))) {
          speak(m[1]);
          pending = pending.slice(m[0].length);
        }
      };
      // The brain adds live data, Gmail, PC control, memory and reminders,
      // streamed so speech starts on the first sentence. If it fails before
      // answering, we fall back to plain streaming chat below.
      if (s.model !== LOCAL_MODEL && isSynced()) {
        try {
          const r = await fetch(hub() + '/v1/igris/reply/stream', {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            // events: status frames (effort, tool use) for the orb, mixed into the text
            body: JSON.stringify({
              conversation_id: temporaryRef.current ? 'hud-temporary' : 'voice',
              messages,
              events: true,
              image: (!temporaryRef.current && visionRef.current && visionFrame.grab()) || undefined,
            }),
            signal: abort.signal,
          });
          if (!r.ok || !r.body) throw new Error(`brain ${r.status}`);
          const reader = r.body.getReader();
          const dec = new TextDecoder();
          let partial = '';
          const onEvent = (ev: OrbEvent) => {
            if (runId !== runIdRef.current) return;
            const o = orbRef.current;
            if (ev.type === 'silent') {
              silentTalon = true;
              return;
            }
            if (ev.type === 'effort') o.effort = ev.level;
            else if (ev.type === 'tool') {
              o.tools = Math.max(0, o.tools + (ev.phase === 'start' ? 1 : -1));
              const at = Date.now();
              if (ev.phase === 'start') {
                const id = `${ev.name}-${at}-${toolChipSeq.current++}`;
                setToolChips((c) => [...c.slice(-2), { id, name: ev.name, running: true, at }]);
              } else {
                setToolChips((c) => {
                  const idx = c.map((x) => x.name === ev.name && x.running).lastIndexOf(true);
                  if (idx < 0) return c;
                  return c.map((x, i) => (i === idx ? { ...x, running: false, at } : x));
                });
              }
              // Igris is about to drive the PC: shrink the camera to a floating window.
              if (ev.phase === 'start' && visionRef.current && /^(browser_|desktop_|open_app|open_website)/.test(ev.name))
                visionMini.current?.();
            }
            else if (ev.type === 'error') orbBeat('errorAt');
          };
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            const { text: chunk, events, rest } = splitStatusFrames(partial + dec.decode(value, { stream: true }));
            partial = rest;
            events.forEach(onEvent);
            if (chunk) feed(chunk);
          }
        } catch {
          if (runId !== runIdRef.current) return;
        } finally {
          orbRef.current.tools = 0;
          setToolChips((c) => c.map((x) => (x.running ? { ...x, running: false, at: Date.now() } : x)));
          pollRef.current?.(); // "vision mode" and similar commands show at once
        }
      }
      for (const [url, req, headers] of full || silentTalon ? [] : routes) {
        try {
          for await (const { delta } of streamTokens(url, req, abort.signal, headers)) feed(delta);
          break;
        } catch (e) {
          if (runId !== runIdRef.current) return;
          if (full) break; // never splice a reply from two models
          // Insert the notice above the (still empty) reply line that deltas fill.
          const note: Line = { role: 'system', text: `Cloud unavailable, using local model (${(e as Error).message}).` };
          setLog((l) => [...l.slice(0, -1), note, l[l.length - 1]]);
        }
      }
      if (!full && runId === runIdRef.current) {
        if (silentTalon) {
          // Action-only Talon command: keep the user line, drop the empty reply line.
          historyRef.current.pop();
          setLog((l) => l.slice(0, -1));
        } else {
          // An empty answer means the server heard Igris's own voice (from this or the
          // desktop app) and dropped it: take the misheard line back out, quietly.
          historyRef.current.pop();
          setLog((l) => [...l.slice(0, -2), { role: 'system', text: `Ignored "${text}" (my own voice).` }]);
        }
      }
      if (!silentTalon) {
        speak(pending);
        await playing;
      }

      if (runId !== runIdRef.current) return;
      if (full) orbBeat('doneAt');
      orbRef.current.effort = 'easy';
      if (full) {
        // History goes back to the cloud, so store it without the creator's name.
        historyRef.current.push({ role: 'assistant', content: cleanForSpeech(full) });
        if (!temporaryRef.current) void logTurn(text, cleanForSpeech(full, s.creator), rememberHistory); // PC and phone share it
      }
      awakeRef.current = Date.now() + FOLLOW_UP_MS;
      if (!silentTalon) markSpoke();
      setAwakeUntil(awakeRef.current);
      abortRef.current = null;
      resume();
    },
    [go, orbBeat, playBrowser, playKokoro, rememberHistory, resume, say],
  );

  /** Speak a server event (fired reminder, morning brief) without asking the model. */
  const announce = useCallback(
    async (text: string) => {
      const runId = ++runIdRef.current;
      const s = settingsRef.current;
      const shown = cleanForSpeech(text, s.creator);
      say({ role: 'igris', text: shown });
      spokenRef.current = shown;
      go('speaking');
      for (const part of shown.match(/[^.!?…।]+[.!?…।]*\s*/g) || [shown]) {
        if (runId !== runIdRef.current) return;
        if (s.engine !== 'browser') {
          const blob = await (s.engine === 'igris'
            ? igrisSpeech(part, undefined, s.igrisVoice)
            : synthesizeSpeech(part, { voiceId: s.kokoroVoice, speed: s.rate })).catch(() => null);
          if (blob) await playKokoro(blob, runId);
          else await playBrowser(part, runId);
        } else await playBrowser(part, runId);
      }
      markSpoke();
      if (runId === runIdRef.current) resume();
    },
    [go, playBrowser, playKokoro, resume, say],
  );

  const stopPreview = useCallback(() => {
    previewAbortRef.current?.abort();
    previewAbortRef.current = null;
    if (previewAudioRef.current) {
      previewAudioRef.current.pause();
      previewAudioRef.current = null;
    }
    if (typeof speechSynthesis !== 'undefined') speechSynthesis.cancel();
    setPreviewing(false);
  }, []);

  useEffect(() => () => stopPreview(), [stopPreview]);

  const previewVoice = async () => {
    interrupt();
    stopPreview();
    const s = settingsRef.current;
    const voiceId = s.engine === 'igris' ? s.igrisVoice : s.engine === 'kokoro' ? s.kokoroVoice : s.browserVoice;
    const sample = previewSample(s.engine, voiceId, s.lang);
    const ctrl = new AbortController();
    previewAbortRef.current = ctrl;
    setPreviewing(true);
    setPreviewNote('');
    try {
      if (s.engine === 'browser') {
        if (onPhone()) {
          await speakNative(sample, s.lang);
          return;
        }
        await new Promise<void>((resolve) => {
          const u = new SpeechSynthesisUtterance(sample);
          const v = pickBrowserVoice(s.browserVoice);
          if (v) u.voice = v;
          u.lang = s.lang;
          u.rate = s.rate;
          u.onend = u.onerror = () => resolve();
          speechSynthesis.speak(u);
        });
        return;
      }
      const blob =
        s.engine === 'kokoro'
          ? await synthesizeSpeech(sample, {
              voiceId: s.kokoroVoice,
              speed: s.rate,
              signal: ctrl.signal,
            })
          : await igrisSpeech(sample, ctrl.signal, s.igrisVoice);
      if (ctrl.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      try {
        const audio = new Audio(url);
        previewAudioRef.current = audio;
        await new Promise<void>((resolve, reject) => {
          audio.onended = () => resolve();
          audio.onerror = () => reject(new Error('Audio playback failed'));
          void audio.play().catch(reject);
        });
      } finally {
        URL.revokeObjectURL(url);
      }
    } catch (e) {
      if ((e as Error)?.name !== 'AbortError') {
        setPreviewNote(`Preview failed: ${(e as Error)?.message || e}`);
      }
    } finally {
      previewAudioRef.current = null;
      if (previewAbortRef.current === ctrl) previewAbortRef.current = null;
      setPreviewing(false);
    }
  };

  const applyPilot = useCallback(async (on: boolean): Promise<{ on?: boolean; say?: string } | null> => {
    if (pilotBusy.current) return null;
    pilotBusy.current = true;
    pilotSeq.current += 1; // ignore polls that started before this switch
    try {
      const r = await fetch(`${hub()}/v1/igris/pilot?on=${on}`, { method: 'POST', headers: authHeaders() });
      const d = r.ok ? await r.json() : null;
      pilotSeq.current += 1; // ignore polls started while the request was in flight
      if (!d) return null;
      const next = d.on ? 'ready' : '';
      pilotRef.current = next;
      setPilot(next);
      pollRef.current?.();
      return d;
    } catch {
      pilotSeq.current += 1;
      return null;
    } finally {
      pilotBusy.current = false;
    }
  }, []);

  const togglePilot = () => {
    void applyPilot(!pilotRef.current).then((d) => {
      if (d?.say) void announce(d.say);
    });
  };

  const setPilotFromVoice = useCallback(
    async (on: boolean) => {
      const d = await applyPilot(on);
      if (d?.say) await announce(d.say);
    },
    [announce, applyPilot],
  );

  // Reminders and the morning brief. While this page is listening it speaks
  // them and the background desktop app keeps its mic off (no double answers).
  useEffect(() => {
    const tick = () => {
      // While the setup records your voice the desktop app must not answer it either.
      const listening = streamRef.current || tourRef.current !== null ? 1 : 0;
      const seq = pilotSeq.current;
      fetch(`${hub()}/v1/igris/events?client=hud&listening=${listening}`, { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          const token = d?.palette?.open || 0;
          if (!onPhone() && document.hasFocus() && token > lastPalette.current && token !== d?.palette?.cancel && Math.abs(Date.now() - token * 1000) < 5000) {
            lastPalette.current = token;
            openPalette(token);
          }
          if (d?.look === 'humanoid' || d?.look === 'orb') setLookState(d.look);
          if (seq === pilotSeq.current) {
            const p = d?.pilot_on ? d.pilot_status || 'ready' : '';
            pilotRef.current = p;
            setPilot(p);
          }
          // "learn my voice" said to the desktop app: open the voice setup here
          const at = d?.voice_setup_at ?? 0;
          if (voiceSetupSeen.current >= 0 && at > voiceSetupSeen.current) setTour(VOICE);
          voiceSetupSeen.current = at;
          if (Array.isArray(d?.subagents)) {
            setToolChips((c) => [
              ...c.filter((x) => !x.id.startsWith('sa-')),
              ...d.subagents.map((sg: any) => ({ id: `sa-${sg.id}`, name: sg.title || 'helper', running: true, at: Date.now() })),
            ].slice(-4));
          }
          // "vision mode" / "exit vision mode", said here or to the desktop app
          const va = d?.vision_at ?? 0;
          if (visionSeen.current >= 0 && va > visionSeen.current) setVision(!!d?.vision_on);
          visionSeen.current = va;
          // "Igris, start listening" / "stop listening" from the desktop wake ear (or typed provider)
          const la = d?.listen_at ?? 0;
          if (voiceSeen.current >= 0 && la > voiceSeen.current) {
            if (d?.listen_on) {
              if (!streamRef.current && !onPhone()) void micCtl.current.start();
            } else if (streamRef.current) {
              micCtl.current.stop();
              resume();
              say({ role: 'system', text: LISTEN_HINT });
            }
          }
          voiceSeen.current = la;
          for (const ev of d?.events ?? []) {
            if (phaseRef.current === 'idle' || phaseRef.current === 'listening') void announce(ev.text);
            else say({ role: 'system', text: ev.text });
          }
        })
        .catch(() => undefined);
    };
    let timer = 0;
    const loop = () => {
      tick();
      timer = window.setTimeout(loop, pilotRef.current ? 900 : 2000);
    };
    pollRef.current = tick;
    loop(); // at once, so the saved look (orb or humanoid) shows on open
    return () => window.clearTimeout(timer);
  }, [announce, say]);

  /** Shared by both ears: filter noise, apply the wake word, then answer. */
  const handleHeard = useCallback(
    async (raw: string) => {
      let said = raw.trim();
      console.info('[igris] heard:', JSON.stringify(said));
      if (LISTEN_OFF.test(said)) {
        interrupt();
        micCtl.current.stop();
        resume();
        say({ role: 'system', text: LISTEN_HINT });
        return;
      }
      if (LISTEN_ON.test(said)) {
        if (streamRef.current) say({ role: 'system', text: 'Already listening.' });
        else void micCtl.current.start();
        return;
      }
      // Always listening: speaking over Igris interrupts it (echo of its own
      // voice was already filtered out by the recognizer).
      if (phaseRef.current === 'thinking' || phaseRef.current === 'speaking') {
        if (!settingsRef.current.bargeIn) return;
        // Only you stop it: a stop word, or words that are mostly not its own.
        if (!STOP_WORDS.test(said) && !isBargeIn(said, spokenRef.current)) return;
        interrupt();
      }
      // "stop" / "wait" just silences Igris (already done above); no reply.
      if (STOP_WORDS.test(said)) return resume();
      const ignore = (why: string) => {
        if (said) setLog((l) => [...l, { role: 'system', text: `Ignored “${said}” (${why}).` }]);
        resume();
      };
      // Whisper hallucinates short filler on near-silence; ignore it.
      if (said.length < 2 || /^(thank you\.?|you\.?|bye\.?|\.+)$/i.test(said)) return ignore('sounded like noise');
      if (settingsRef.current.wakeWord) {
        // ponytail: fuzzy list of how speech-to-text tends to mishear "Igris".
        const WAKE = /\b(igris|igriss|ultran|altron|alltron|all tron|ul tron|ultra on)\b/i;
        // Only the first question needs the wake word; follow-ups within
        // FOLLOW_UP_MS of Igris finishing a reply are heard directly.
        const awake = Date.now() < awakeRef.current;
        if (!awake && !WAKE.test(said)) return ignore('no “Igris” wake word — turn it off in Settings to talk freely');
        if (!awake) orbBeat('wakeAt');
        said = said.replace(new RegExp(`^.*?${WAKE.source}[,.!?]?\\s*`, 'i'), '') || 'Yes?';
      }
      const talon = talonCommand(said);
      if (talon) {
        await setPilotFromVoice(talon === 'on');
        return;
      }
      await respond(said);
    },
    [interrupt, orbBeat, respond, resume, say, setPilotFromVoice],
  );
  heardRef.current = (said) => void handleHeard(said);
  bargeRef.current = () => {
    interrupt();
    resume();
  };

  const finishUtterance = useCallback(async () => {
    go('thinking');
    const blob = await stopRecorder();
    console.info('[igris] utterance recorded:', blob?.size ?? 0, 'bytes');
    if (!blob || blob.size < 2000) return resume();
    try {
      const { text } = await transcribeAudio(blob, 'utterance.webm');
      await handleHeard(text || '');
    } catch (e) {
      orbBeat('errorAt');
      say({ role: 'system', text: `Didn't catch that: ${(e as Error).message}` });
      resume();
    }
  }, [go, handleHeard, orbBeat, resume, say, stopRecorder]);

  // ---------------------------------------------------------------- session
  const loadMics = useCallback(async () => {
    const list: { id: string; label: string }[] = [];
    try {
      if (navigator.mediaDevices?.enumerateDevices) {
        const devices = await navigator.mediaDevices.enumerateDevices();
        const seen = new Set<string>();
        // Windows often makes Stereo Mix / loopback the default "recording device": never offer it as a mic.
        const loopback = /stereo mix|what u hear|wave out|loopback|sound mapper|virtual|voicemeeter|vb-audio|cable|sidetone/i;
        for (const d of devices) {
          if (d.kind !== 'audioinput' || !d.deviceId || d.deviceId === 'default' || d.deviceId === 'communications') continue;
          const label = d.label || `Microphone ${list.length + 1}`;
          if (loopback.test(label) || seen.has(d.deviceId)) continue;
          seen.add(d.deviceId);
          list.push({ id: d.deviceId, label });
        }
      }
    } catch {
      /* enumerateDevices unavailable or blocked */
    }
    setMics(list);
    setMicsLoaded(true);
    // Never leave a fresh install on "System default" when that is a loopback device.
    if (list.length && !settingsRef.current.mic) {
      const pref = list.find((m) => /headset|earphone|headphone|boom|airpods|buds/i.test(m.label)) ?? list[0];
      const next = { ...settingsRef.current, mic: pref.id };
      settingsRef.current = next;
      try {
        localStorage.setItem('igris.settings', JSON.stringify(next));
      } catch {
        /* private mode */
      }
      setSettings(next);
    }
    return list;
  }, []);
  useEffect(() => {
    void loadMics();
    const md = navigator.mediaDevices;
    if (!md?.addEventListener) return;
    const onDevices = () => void loadMics();
    md.addEventListener('devicechange', onDevices);
    return () => md.removeEventListener('devicechange', onDevices);
  }, [loadMics]);

  const startMic = useCallback(async () => {
    try {
      const audio: MediaTrackConstraints = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
      const open = (id: string) =>
        navigator.mediaDevices.getUserMedia({ audio: id ? { ...audio, deviceId: { exact: id } } : audio });
      let want = settingsRef.current.mic;
      let stream: MediaStream;
      try {
        stream = await open(want);
      } catch (e) {
        if (!want) throw e;
        // The chosen device was unplugged or is blocked: fall back to the system default.
        stream = await open('');
        want = '';
        say({ role: 'system', text: 'Selected microphone unavailable: using the system default microphone.' });
      }
      // First run (or before mic permission): labels are visible only after a capture starts.
      // Load them now and move off a loopback default onto the picked real microphone.
      const listed = await loadMics();
      const picked = settingsRef.current.mic;
      const activeId = stream.getAudioTracks()[0]?.getSettings().deviceId || '';
      if (!want && listed.length && picked && picked !== activeId) {
        try {
          const better = await open(picked);
          stream.getTracks().forEach((t) => t.stop());
          stream = better;
        } catch {
          /* keep the stream we already have */
        }
      }
      const ctx = ctxRef.current ?? new AudioContext();
      ctxRef.current = ctx;
      await ctx.resume().catch(() => undefined); // created suspended in some browsers
      const mic = ctx.createAnalyser();
      mic.fftSize = 1024;
      const src = ctx.createMediaStreamSource(stream);
      src.connect(mic);
      // Keep the last 20 s of raw mic audio, so the voice check gets exactly the
      // sentence the browser ears heard. ponytail: ScriptProcessor is deprecated but
      // needs no extra worklet file; AudioWorklet if browsers ever drop it.
      const tap = ctx.createScriptProcessor(4096, 1, 1);
      const mute = ctx.createGain();
      mute.gain.value = 0;
      const ring: Ring = {
        buf: new Float32Array(ctx.sampleRate * 20),
        pos: 0,
        rate: ctx.sampleRate,
        stop: () => (src.disconnect(), tap.disconnect()),
      };
      tap.onaudioprocess = (e) => {
        const x = e.inputBuffer.getChannelData(0);
        for (let i = 0; i < x.length; i++) ring.buf[(ring.pos + i) % ring.buf.length] = x[i];
        ring.pos += x.length;
      };
      src.connect(tap);
      tap.connect(mute);
      mute.connect(ctx.destination);
      pcmRef.current?.stop();
      pcmRef.current = ring;
      streamRef.current = stream;
      micAnalyserRef.current = mic;
      vadRef.current.floor = 0.01;
      if (phaseRef.current === 'idle') resume();
    } catch (e) {
      orbBeat('errorAt');
      say({ role: 'system', text: `Microphone unavailable: ${(e as Error).message}` });
    }
  }, [loadMics, orbBeat, resume, say]);

  // Turning Talon on from the HUD should listen for the task immediately (typed input still works).
  useEffect(() => {
    if (!pilot) {
      pilotMicTried.current = false;
      return;
    }
    if (pilotMicTried.current || onPhone() || streamRef.current) return;
    pilotMicTried.current = true;
    void startMic();
  }, [pilot, startMic]);

  const stopMic = useCallback(() => {
    void stopRecorder();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    pcmRef.current?.stop();
    pcmRef.current = null;
    micAnalyserRef.current = null;
    if (phaseRef.current === 'listening') go('idle');
  }, [go, stopRecorder]);
  micCtl.current.stop = stopMic;
  micCtl.current.start = startMic;

  const shutdown = useCallback(() => {
    interrupt();
    stopMic();
    void ctxRef.current?.close();
    ctxRef.current = null;
    outAnalyserRef.current = null;
    go('idle');
  }, [go, interrupt, stopMic]);

  /** X / Esc: stop voice mode and close the HUD window (the tray/orb stay alive). */
  const closeHud = useCallback(() => {
    shutdown();
    void (async () => {
      try {
        const r = await fetch(`${hub()}/v1/igris/close-hud`, {
          method: 'POST',
          headers: authHeaders(),
        });
        const d = (await r.json().catch(() => null)) as { desktop?: boolean } | null;
        if (d?.desktop) {
          window.setTimeout(() => {
            try {
              window.close();
            } catch {
              /* the desktop app closes its Edge window */
            }
          }, 120);
          return;
        }
      } catch {
        /* fall through to the closed screen */
      }
      window.setTimeout(() => {
        try {
          window.close();
        } catch {
          /* browser keeps the tab open */
        }
      }, 60);
      setHudClosed(true);
    })();
  }, [hub, shutdown]);

  /** Core / Space: start listening, stop listening, or interrupt a reply. */
  const onCore = useCallback(() => {
    const p = phaseRef.current;
    if (p === 'thinking' || p === 'speaking') {
      interrupt();
      resume();
    } else if (onPhone()) {
      phoneEarsRef.current = !phoneEarsRef.current;
      if (!phoneEarsRef.current) stopNative();
      resume();
    } else if (streamRef.current) stopMic();
    else void startMic();
  }, [interrupt, resume, startMic, stopMic]);

  const sendTyped = (e: React.FormEvent) => {
    e.preventDefault();
    const t = draft.trim();
    if (!t) return;
    setDraft('');
    if (LISTEN_OFF.test(t)) {
      interrupt();
      micCtl.current.stop();
      resume();
      say({ role: 'system', text: LISTEN_HINT });
      return;
    }
    if (LISTEN_ON.test(t)) {
      if (streamRef.current) say({ role: 'system', text: 'Already listening.' });
      else void micCtl.current.start();
      return;
    }
    const talon = talonCommand(t);
    if (talon) {
      interrupt();
      void setPilotFromVoice(talon === 'on');
      return;
    }
    interrupt();
    void stopRecorder();
    void respond(t);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Enter' && e.repeat && composerOpen) {
        e.preventDefault();
        return;
      }
      const typing = (e.target as HTMLElement)?.closest('input, textarea, select');
      if (settings.paletteShortcut !== 'off' && e.ctrlKey && e.shiftKey && !e.altKey && !e.metaKey && e.code === settings.paletteShortcut) {
        e.preventDefault();
        if (!e.repeat && !paletteOpen) openPalette();
      } else if (paletteOpen && e.key === 'Escape') {
        e.preventDefault();
        dismissPalette();
      } else if (paletteOpen) {
        return;
      } else if (e.code === 'Space' && !typing) {
        e.preventDefault();
        onCore();
      } else if (e.key === 'Escape') {
        if (showSettings) setShowSettings(false);
        else if (actions) setActions(null);
        else if (sheet) setSheet(null);
        else if (composerOpen) setComposerOpen(false);
        else if (!pilot) {
          // While Talon is active, Esc is reserved for its double-Esc stop.
          void closeHud();
        }
      } else if (!typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const k = e.key.toLowerCase();
        if (k === 't') {
          e.preventDefault();
          setSheet((s) => (s === 'log' ? null : 'log'));
        } else if (k === 'i') {
          e.preventDefault();
          setRightTab('system');
          setSheet((s) => (s === 'sys' && rightTab === 'system' ? null : 'sys'));
        } else if (k === 'm') {
          e.preventDefault();
          setRightTab('missions');
          setSheet((s) => (s === 'sys' && rightTab === 'missions' ? null : 'sys'));
        } else if (k === 'k') {
          e.preventDefault();
          setRightTab('knowledge');
          setSheet((s) => (s === 'sys' && rightTab === 'knowledge' ? null : 'sys'));
        } else if (k === 'p') {
          e.preventDefault();
          setRightTab('permissions');
          setSheet((s) => (s === 'sys' && rightTab === 'permissions' ? null : 'sys'));
        } else if (k === 'a') {
          e.preventDefault();
          setRightTab('autopilot');
          setSheet((s) => (s === 'sys' && rightTab === 'autopilot' ? null : 'sys'));
        } else if (k === 'r') {
          e.preventDefault();
          setRightTab('research');
          setSheet((s) => (s === 'sys' && rightTab === 'research' ? null : 'sys'));
        } else if (k === 'c') {
          e.preventDefault();
          setRightTab('connectors');
          setSheet((s) => (s === 'sys' && rightTab === 'connectors' ? null : 'sys'));
        } else if (k === 'd') {
          e.preventDefault();
          setRightTab('coding');
          setSheet((s) => (s === 'sys' && rightTab === 'coding' ? null : 'sys'));
        } else if (k === 'n') {
          e.preventDefault();
          setRightTab('meeting');
          setSheet((s) => (s === 'sys' && rightTab === 'meeting' ? null : 'sys'));
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [actions, closeHud, composerOpen, onCore, paletteOpen, pilot, rightTab, settings.paletteShortcut, sheet, showSettings]);

  const openSystem = () => {
    if (sheet === 'sys' && rightTab === 'system') {
      setSheet(null);
      return;
    }
    setRightTab('system');
    setSheet('sys');
  };
  const openHub = () => {
    if (sheet === 'sys' && rightTab !== 'system') {
      setSheet(null);
      return;
    }
    if (rightTab === 'system') setRightTab('missions');
    setSheet('sys');
  };

  useEffect(() => () => shutdown(), [shutdown]);
  // The setup's sentences start with "Igris": don't answer them.
  useEffect(() => {
    if (tour !== null) {
      interrupt();
      stopMic();
    }
  }, [tour, interrupt, stopMic]);

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    if (typeof speechSynthesis === 'undefined') return () => clearInterval(id); // Android WebView
    const loadVoices = () => setVoices(speechSynthesis.getVoices());
    loadVoices();
    speechSynthesis.addEventListener('voiceschanged', loadVoices);
    return () => {
      clearInterval(id);
      speechSynthesis.removeEventListener('voiceschanged', loadVoices);
    };
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [log]);

  // ------------------------------------------------------- VAD + spectrum loop
  useEffect(() => {
    const canvas = canvasRef.current!;
    // The v3 neural orb needs WebGL2; without it (or if chosen in Settings) the classic web is drawn.
    const orb = settingsRef.current.orb === 'neural' ? NeuralOrb.create(canvas) : null;
    const g = orb ? null : canvas.getContext('2d');
    const buf = new Float32Array(1024);
    const mesh = orb ? null : makeMesh();
    const orbParams = new OrbParams();
    const orbDemo = new URLSearchParams(window.location.search).has('orbdemo'); // tour of every state
    let orbState: OrbState = 'idle';
    let orbSince = 0;
    let lastT = 0;
    let lastPhase = '';
    let raf = 0;

    const rms = (a: AnalyserNode | null) => {
      if (!a) return 0;
      a.getFloatTimeDomainData(buf);
      let s = 0;
      for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
      return Math.sqrt(s / buf.length);
    };

    const frame = (t: number) => {
      cancelAnimationFrame(raf); // the background ticker may call this too
      raf = requestAnimationFrame(frame);
      const p = phaseRef.current;
      const micLevel = rms(micAnalyserRef.current);

      if (p === 'listening' && recorderRef.current) {
        const v = vadRef.current;
        const thr = Math.max(THRESHOLDS[settingsRef.current.sensitivity - 1] ?? 0.018, v.floor * 3);
        if (!v.speech) v.floor = v.floor * 0.98 + Math.min(micLevel, 0.05) * 0.02;
        if (micLevel > thr) {
          v.belowSince = 0;
          if (!v.aboveSince) v.aboveSince = t;
          if (!v.speech && t - v.aboveSince > ONSET_MS) {
            v.speech = true;
            v.speechStart = t;
          }
        } else {
          v.aboveSince = 0;
          if (!v.belowSince) v.belowSince = t;
        }
        if (v.speech && ((v.belowSince && t - v.belowSince > settingsRef.current.pauseMs) || t - v.speechStart > MAX_UTTERANCE_MS)) {
          void finishUtterance();
        } else if (!v.speech && t - v.recStart > IDLE_RECORDER_RESET_MS) {
          void stopRecorder().then(() => phaseRef.current === 'listening' && startRecorder());
        }
      }

      // Browser voices expose no audio stream, so animate a synthetic level.
      const speakingLevel = outAnalyserRef.current && sourceRef.current
        ? rms(outAnalyserRef.current) * 4
        : 0.35 + 0.25 * Math.sin(t / 90) * Math.sin(t / 233);
      const target = p === 'speaking' ? speakingLevel : p === 'listening' ? micLevel * 6 : 0;
      levelRef.current += (Math.min(target, 1) - levelRef.current) * 0.25;
      const lvl = levelRef.current;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const size = canvas.clientWidth;
      if (canvas.width !== Math.round(size * dpr)) {
        canvas.width = canvas.height = Math.round(size * dpr);
      }

      if (orb && !orb.contextLost && lookRef.current !== 'humanoid') {
        const o = orbRef.current;
        const tour = orbDemo ? demoFrame(t / 1000) : null;
        const state = tour?.state ?? resolveOrbState({ phase: p, effort: o.effort, tools: o.tools, wakeAt: o.wakeAt, doneAt: o.doneAt, errorAt: o.errorAt, now: t });
        if (state !== orbState) {
          orbState = state;
          orbSince = t;
        }
        const dt = lastT ? (t - lastT) / 1000 : 0;
        lastT = t;
        orb.render({
          t: t / 1000,
          dt,
          params: orbParams.step(state, dt),
          stateAge: (t - orbSince) / 1000,
          amp: tour ? tour.amp : p === 'speaking' ? lvl : 0,
          listen: tour ? tour.listen : p === 'listening' ? lvl : 0,
          sinceWake: tour ? tour.sinceWake : (t - o.wakeAt) / 1000,
          sinceDone: tour ? tour.sinceDone : (t - o.doneAt) / 1000,
          accent: ACCENTS[settingsRef.current.accent].c,
        });
        return;
      }
      if (!g || !mesh) return;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, size, size);
      const c = size / 2;
      const col = ACCENTS[settingsRef.current.accent].c;

      // Igris's mind: synapses fire on each change of state, with the voice, and nonstop while thinking
      if (p !== lastPhase) {
        fire(mesh, p === 'thinking' ? 14 : p === 'idle' ? 2 : 8, 6);
        lastPhase = p;
      }
      const rate = p === 'thinking' ? 0.45 : p === 'idle' ? 0.012 : 0.03 + lvl * 0.9;
      if (Math.random() < rate) fire(mesh, 1 + Math.floor(lvl * 3), 4);
      drawSphere(g, mesh, c, size * 0.26, t, lvl, col);
    };
    raf = requestAnimationFrame(frame);
    // Animation frames stop in a background tab, which would stop voice detection
    // too. A worker's timer keeps running there.
    const ticker = new Worker(new URL('../lib/ticker.worker.ts', import.meta.url), { type: 'module' });
    ticker.onmessage = () => {
      if (document.hidden) frame(performance.now());
    };
    return () => {
      ticker.terminate();
      cancelAnimationFrame(raf);
      orb?.dispose();
    };
  }, [finishUtterance, startRecorder, stopRecorder, settings.orb]);

  // ------------------------------------------------------------------- view
  const accent = ACCENTS[settings.accent].c;
  const accent2 = ACCENTS[settings.accent].c2;
  const hour = now.getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  const lastCaptions = log.filter((l) => l.role !== 'system' && l.text).slice(-2);
  // Once Igris has finished answering (speech over / back to standby), fade the overlay out.
  const [captionsHidden, setCaptionsHidden] = useState(false);
  const captionSig = lastCaptions.map((l) => `${l.role}:${l.text}`).join('\n');
  const replyDone = phase !== 'thinking' && phase !== 'speaking' && lastCaptions[lastCaptions.length - 1]?.role === 'igris';
  const hideMs = settings.hideReply === 'off' ? 0 : Number(settings.hideReply) * 1000;
  useEffect(() => {
    setCaptionsHidden(false);
    if (!hideMs || !replyDone) return;
    const t = window.setTimeout(() => setCaptionsHidden(true), hideMs);
    return () => window.clearTimeout(t);
  }, [captionSig, replyDone, hideMs]);
  const statNow = now.getTime() / 1000;
  const fallbackChips = toolChips.length
    ? []
    : (stats?.actions ?? [])
        .filter((a) => statNow - a.ts >= -5 && statNow - a.ts < 15)
        .filter((a, i, arr) => arr.findIndex((x) => x.tool === a.tool) === i)
        .slice(0, 3)
        .map((a) => ({ id: `stat-${a.ts}-${a.tool}`, name: a.tool, running: statNow - a.ts < 6, at: a.ts * 1000 }));
  const orbitChips = [...toolChips, ...fallbackChips].slice(-3);
  const orbitAngles = [-52, 52, 176];
  const listening = (!!streamRef.current || phoneEarsRef.current) && phase !== 'idle';
  const statusText = {
    idle: 'Standby',
    listening:
      settings.wakeWord && now.getTime() >= awakeUntil
        ? 'Listening for “Igris”'
        : settings.wakeWord
          ? `Listening · follow-up ${Math.max(0, Math.ceil((awakeUntil - now.getTime()) / 1000))}s`
          : 'Listening',
    thinking: 'Processing',
    speaking: 'Speaking',
  }[phase];

  return (
    <div
      className={`jv jv-${phase} jv-look-${look} ${vision && visionFloat === 'none' ? 'jv-vision-full' : ''} ${vision && visionFloat === 'app' ? 'jv-vision-mini' : ''}`}
      style={{ '--acc': accent, '--acc2': accent2 } as React.CSSProperties}
    >
      {vision && (
        <VisionMode
          onExit={() => setVision(false)}
          onFloat={setVisionFloat}
          miniRef={visionMini}
          busy={phase === 'thinking' || phase === 'speaking'}
          onGesture={(g) => {
            if (g === 'stop') interrupt(); // open palm held while Igris talks
            else void respond('What is this?'); // finger held up: ask about what's in view
          }}
        />
      )}
      {vision && visionFloat === 'none' && (
        <div className={`jv-captions${captionsHidden ? ' is-hidden' : ''}`} aria-live="polite" aria-hidden={captionsHidden || undefined}>
          {[...log]
            .filter((l) => l.role !== 'system')
            .slice(-2)
            .map((l, i) => (
              <p key={i} className={`jv-cap jv-cap-${l.role}`}>
                {l.text || '···'}
              </p>
            ))}
        </div>
      )}
      {look === 'humanoid' && (
        <div className="jv-humanoid" aria-hidden>
          <iframe ref={humanoidRef} src={`${humanoidOrigin}/sentinel/index.html`} title="Igris humanoid" tabIndex={-1}
            // its own opaque origin: code it loads from the CDN can never call Igris's API
            sandbox="allow-scripts" />
        </div>
      )}
      <style>{CSS}</style>
      <div className="ig-ambient" aria-hidden>
        <span className="ig-aurora ig-aurora-1" />
        <span className="ig-aurora ig-aurora-2" />
        <span className="ig-aurora ig-aurora-3" />
        <span className="ig-stars" />
        <span className="ig-vignette" />
      </div>

      {/* Credit on every launch and in every screen recording */}
      <div className="jv-splash" aria-hidden>
        <img className="ig-splash-orb" src="/igris-logo.png" alt="" />
        <div className="jv-brand">Igris</div>
        <div className="jv-sub">Your personal AI workspace</div>
        <div className="jv-sub jv-url">{REPO}</div>
      </div>

      <header className="ig-brand-row">
        <div className="ig-wordmark" aria-label="Igris">
          {['I', 'G', 'R', 'I', 'S'].map((ch, i) => (
            <span key={i}>
              {ch}
              {i < 4 && <i aria-hidden>·</i>}
            </span>
          ))}
        </div>
        <div className="ig-brand-sub">
          <span>Aurora neural interface</span>
          <i aria-hidden>·</i>
          <span className="ig-brand-status">
            {link === 'pc' ? 'Online' : link === 'synced' ? 'Linked to PC' : 'Standalone'}
          </span>
        </div>
        <div className="ig-brand-credit">{temporary ? 'TEMPORARY CHAT' : 'IGRIS'}</div>
      </header>

      <nav className="ig-top-actions" aria-label="Igris controls">
        <div className="jv-clock" aria-label="Current time">
          <span>{now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
          <small>{now.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })}</small>
        </div>
        <button
          className={`jv-icon ${vision ? 'jv-icon-on' : ''}`}
          onClick={() => setVision((v) => !v)}
          aria-label={vision ? 'Exit vision mode' : 'Vision mode'}
          aria-pressed={vision}
          title="Vision mode: show Igris anything through your webcam"
        >
          <Eye size={18} />
        </button>
        <button
          className={`jv-icon ${sheet === 'log' ? 'jv-icon-on' : ''}`}
          onClick={() => setSheet((s) => (s === 'log' ? null : 'log'))}
          aria-label="Conversation transcript (T)"
          aria-pressed={sheet === 'log'}
          title="Transcript (T)"
        >
          <MessageSquare size={18} />
        </button>
        <button
          className={`jv-icon ${sheet === 'sys' && rightTab === 'system' ? 'jv-icon-on' : ''}`}
          onClick={openSystem}
          aria-label="System and activity (I)"
          aria-pressed={sheet === 'sys' && rightTab === 'system'}
          title="System & activity (I)"
        >
          <Gauge size={18} />
        </button>
        <button
          className={`jv-icon ${sheet === 'sys' && rightTab !== 'system' ? 'jv-icon-on' : ''}`}
          onClick={openHub}
          aria-label="Missions, Knowledge, Autopilot, Research, Connectors and Permissions (M, K, A, R, C, P)"
          aria-pressed={sheet === 'sys' && rightTab !== 'system'}
          title="Command center: Missions, Knowledge, Autopilot, Research, Connect & Permissions (M / K / A / R / C / P)"
        >
          <Brain size={18} />
        </button>
        <button className="jv-icon" onClick={() => openPalette()} aria-label="Quick actions" title="Quick actions">
          <Keyboard size={18} />
        </button>
        <button className="jv-icon" onClick={() => setShowSettings(true)} aria-label="Settings" title="Settings">
          <Settings2 size={18} />
        </button>
        <button
          className="jv-icon"
          onClick={() => void closeHud()}
          aria-label="Exit voice mode (Esc)"
          title="Exit (Esc)"
        >
          <X size={18} />
        </button>
      </nav>

      <button
        className="ig-edge ig-edge-left"
        onClick={() => setSheet((s) => (s === 'log' ? null : 'log'))}
        onMouseEnter={() => previewSheet('log')}
        onMouseLeave={cancelSheetPreview}
        aria-label="Open conversation transcript (T)"
        title="Conversation (T)"
      >
        <MessageSquare size={15} aria-hidden />
      </button>
      <button
        className="ig-edge ig-edge-right"
        onClick={openSystem}
        onMouseEnter={() => previewSheet('sys')}
        onMouseLeave={cancelSheetPreview}
        aria-label="Open system and activity (I)"
        title="System & activity (I)"
      >
        <Gauge size={15} aria-hidden />
      </button>

      <main className="ig-stage">
        <div className="ig-orb-wrap">
          <span className="ig-orbit-track" aria-hidden />
          {orbitChips.map((c, i) => (
            <span
              key={c.id}
              className={`ig-orbit-chip ${c.running ? 'is-running' : 'is-done'}`}
              style={{ '--a': `${orbitAngles[i] ?? 180}deg` } as React.CSSProperties}
            >
              <i aria-hidden />
              <span>{c.name.replace(/_/g, ' ')}</span>
            </span>
          ))}
          <button
            className="ig-core"
            onClick={onCore}
            aria-label={phase === 'idle' ? 'Start listening' : phase === 'listening' ? 'Stop listening' : 'Interrupt'}
          >
            {/* remounted when the orb style changes: a canvas keeps its first context type */}
            <canvas key={settings.orb} ref={canvasRef} className="ig-core-canvas" aria-hidden />
            <span className="ig-core-halo" aria-hidden />
            <span className="ig-core-ring" aria-hidden />
          </button>
        </div>

        <div className="ig-under">
          <div className="ig-status-line">
            {!onPhone() && look === 'humanoid' && (
              <button
                type="button"
                className={`ig-under-mic ${listening ? 'on' : ''}`}
                onClick={onCore}
                aria-label={listening ? 'Stop listening' : 'Start voice'}
                aria-pressed={listening}
                title={listening ? 'Stop listening (Space)' : 'Talk to Igris (Space)'}
              >
                {phase === 'speaking' || phase === 'thinking' ? <Square size={12} /> : <Mic size={12} />}
                <span>{phase === 'speaking' || phase === 'thinking' ? 'Stop' : listening ? 'Listening' : 'Talk'}</span>
              </button>
            )}
            <div className="jv-status" role="status">
              <span className="jv-dot" />
              {statusText}
            </div>
            {!onPhone() && (
              <button
                type="button"
                className={`ig-mode-pill ${pilot ? 'on' : ''}`}
                onClick={togglePilot}
                aria-pressed={!!pilot}
                title="Talon mode: tell Igris what to do and it drives your mouse and keyboard. Press Esc twice to stop it."
              >
                <Crosshair size={13} aria-hidden />
                {pilot ? `Talon · ${pilot.slice(0, 28)}` : 'Talon mode'}
              </button>
            )}
          </div>
          <p className="jv-live" aria-live="polite">
            {heardLive
              ? `“${heardLive}”`
              : phase === 'idle'
                ? 'Tap the orb or press Space to talk.'
                : phase === 'listening'
                  ? 'Go ahead — I’m listening.'
                  : phase === 'thinking'
                    ? 'Working on it…'
                    : 'Speaking…'}
          </p>
        </div>
      </main>

      {lastCaptions.length > 0 && (
        <div className={`ig-captions${captionsHidden ? ' is-hidden' : ''}`} aria-live="polite" aria-hidden={captionsHidden || undefined}>
          {lastCaptions.map((l, i) => (
            <p key={i} className={`ig-cap ig-cap-${l.role}`}>
              {l.text}
            </p>
          ))}
        </div>
      )}

      {paletteOpen && (
        <dialog className="jv-scrim ig-palette" aria-label="Quick actions"
          ref={(dialog) => {
            paletteDialog.current = dialog;
            if (dialog && !dialog.open) {
              dialog.showModal();
              dialog.querySelector('input')?.focus();
            }
          }}
          onCancel={(event) => { event.preventDefault(); dismissPalette(); }}
          onClick={() => dismissPalette()}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && (event.repeat || event.nativeEvent.isComposing)) {
              event.preventDefault();
              return;
            }
            const rows = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('.jv-reset'));
            if (!rows.length) return;
            const index = rows.indexOf(event.target as HTMLButtonElement);
            if (event.key === 'Enter' && event.target instanceof HTMLInputElement) {
              event.preventDefault();
              rows[0].click();
            } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
              event.preventDefault();
              const next = event.key === 'ArrowDown' ? index + 1 : index < 0 ? rows.length - 1 : index - 1;
              rows[(next + rows.length) % rows.length].focus();
            }
          }}>
          <section className="jv-drawer" onClick={(e) => e.stopPropagation()}>
            <div className="jv-drawer-head"><h2>Quick actions</h2><button className="jv-icon" onClick={() => dismissPalette()} aria-label="Close quick actions"><X size={18} /></button></div>
            <input autoFocus aria-label="Search quick actions" value={paletteQuery} onChange={(e) => setPaletteQuery(e.target.value)} placeholder="Search actions" />
            {[
              { label: 'Ask Igris', run: () => setComposerOpen(true) },
              { label: 'Start or stop listening', run: onCore },
              { label: 'Talon desktop control', run: () => { setDraft('Turn on Talon mode'); setComposerOpen(true); } },
              { label: 'Second Brain', run: () => { setRightTab('knowledge'); setSheet('sys'); } },
              { label: 'Coding Cockpit', run: () => { setRightTab('coding'); setSheet('sys'); } },
              { label: 'Deep Research', run: () => { setRightTab('research'); setSheet('sys'); } },
              { label: 'Permission Center', run: () => { setRightTab('permissions'); setSheet('sys'); } },
              { label: 'Voice settings', run: () => { setSettingsTab('general'); setShowSettings(true); } },
              { label: 'AI models', run: () => { setSettingsTab('models'); setShowSettings(true); } },
            ].filter((item) => item.label.toLowerCase().includes(paletteQuery.trim().toLowerCase())).map((item) => (
              <button type="button" className="jv-reset" key={item.label} onClick={() => { dismissPalette(true); item.run(); }}>{item.label}</button>
            ))}
          </section>
        </dialog>
      )}

      {composerOpen ? (
        <form className="ig-composer" onSubmit={sendTyped}>
          <button
            type="button"
            className={`ig-composer-mic ${listening ? 'on' : ''}`}
            onClick={onCore}
            aria-label={listening ? 'Stop listening' : 'Start listening'}
          >
            {phase === 'speaking' || phase === 'thinking' ? <Square size={16} /> : listening ? <Mic size={18} /> : <MicOff size={18} />}
          </button>
          <label className="sr-only" htmlFor="jv-input">Message Igris</label>
          <input ref={composerRef} id="jv-input" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Message Igris…" autoComplete="off" />
          <button type="submit" className="ig-send" aria-label="Send" disabled={!draft.trim()}>
            <Send size={17} />
          </button>
          <button
            type="button"
            className="ig-composer-close"
            onClick={() => setComposerOpen(false)}
            aria-label="Hide text input"
            title="Hide text input (Esc)"
          >
            <X size={16} />
          </button>
        </form>
      ) : (
        <button
          type="button"
          className="ig-composer-toggle"
          onClick={() => setComposerOpen(true)}
          aria-label="Type a message"
          title="Type instead of speaking"
        >
          <Keyboard size={17} aria-hidden />
          <span>Type</span>
        </button>
      )}

      {sheet === 'log' && (
        <>
          <div className="ig-sheet-scrim" onClick={() => setSheet(null)} aria-hidden />
          <aside className="ig-sheet ig-sheet-left" role="dialog" aria-label="Conversation transcript">
            <header className="ig-sheet-head">
              <div>
                <span className="ig-kicker">Transcript</span>
                <h2>Conversation</h2>
              </div>
              <div className="ig-sheet-actions">
                <button className="jv-icon" onClick={() => setSheet(null)} aria-label="Close transcript" title="Close (Esc)">
                  <X size={18} />
                </button>
              </div>
            </header>
            <div ref={logRef} className="jv-log-body ig-sheet-log" aria-live="polite">
              {!log.some((l) => l.role !== 'system') && (
                <div className="ig-empty">
                  <p>Start a conversation — tap the orb, press <kbd>Space</kbd>, or type below.</p>
                </div>
              )}
              {log.map((l, i) => (l.role !== 'system' || l.text.endsWith('(not your voice).')) && (
                <p key={i} className={`jv-line jv-${l.role}`}>
                  <b>{l.role === 'user' ? 'You' : l.role === 'igris' ? 'Igris' : 'System'}</b>
                  {l.text || <span className="jv-dots" aria-label="thinking">···</span>}
                </p>
              ))}
            </div>
            <footer className="ig-sheet-foot">
              <span className="jv-hint">
                {log.filter((l) => l.role !== 'system').length} messages · press T or Esc to close
              </span>
            </footer>
          </aside>
        </>
      )}

      {sheet === 'sys' && (
        <>
          <div className="ig-sheet-scrim" onClick={() => setSheet(null)} aria-hidden />
          <aside className={`ig-sheet ig-sheet-right ${rightTab !== 'system' ? 'ig-sheet-hub' : ''}`} role="dialog" aria-label="Command center">
            <header className="ig-sheet-head">
              <div>
                <span className="ig-kicker">{HUB_META[rightTab].kicker}</span>
                <h2>{HUB_META[rightTab].title}</h2>
              </div>
              <div className="ig-sheet-actions">
                {rightTab === 'system' && (
                  <button className="jv-icon" onClick={() => { setSheet(null); openActions(); }} aria-label="Full activity log" title="Activity log">
                    <History size={17} />
                  </button>
                )}
                <button className="jv-icon" onClick={() => setSheet(null)} aria-label="Close panel" title="Close (Esc)">
                  <X size={18} />
                </button>
              </div>
            </header>
            <nav className="ig-tabs" role="tablist" aria-label="Command center tabs">
              {HUB_TABS.map((tab) => (
                <button
                  key={tab.id}
                  role="tab"
                  aria-selected={rightTab === tab.id}
                  className={`ig-tab ${rightTab === tab.id ? 'on' : ''}`}
                  onClick={() => setRightTab(tab.id)}
                >
                  {tab.label}
                </button>
              ))}
            </nav>
            <div className="ig-sheet-scroll">
              {rightTab === 'system' && (
                <>
              <section className="ig-section" aria-label="System status">
                <div className="ig-section-head">
                  <h3>System</h3>
                  <span className="ig-section-note">{stats ? `up ${uptime(stats.uptime_s)}` : 'connecting…'}</span>
                </div>
                {stats && (
                  <div className="jv-meters">
                    <Meter label="CPU" pct={stats.cpu} value={`${Math.round(stats.cpu)}%`} spark={cpuHist} />
                    <Meter label="RAM" pct={(100 * stats.ram_used) / stats.ram_total} value={`${stats.ram_used} / ${stats.ram_total} GB`} />
                    {stats.gpu && <Meter label="GPU" pct={stats.gpu.util} value={`${Math.round(stats.gpu.util)}%`} />}
                    {stats.gpu && <Meter label="VRAM" pct={(100 * stats.gpu.vram_used) / stats.gpu.vram_total} value={`${stats.gpu.vram_used} / ${stats.gpu.vram_total} GB`} />}
                  </div>
                )}
                {stats?.health && (
                  <div className="jv-health">
                    <Ring pct={stats.health.score} label="health" />
                    <div className="jv-meters">
                      {stats.health.items.map((i) => (
                        <div key={i.name} title={i.detail}><Meter label={i.name} pct={i.score} value={`${i.score}%`} warn="low" /></div>
                      ))}
                    </div>
                  </div>
                )}
                <dl className="ig-dl">
                  <dt>Model</dt>
                  <dd title={stats?.model}>{stats?.model ? stats.model.split('/').pop() : settings.model === 'igris-free' ? 'Cloud · auto-fallback' : 'Local only'}</dd>
                  {stats?.gpu && <><dt>Graphics</dt><dd>{stats.gpu.name}</dd></>}
                  <dt>Speed</dt>
                  <dd>{!stats ? 'connecting…' : stats.reply_ms ? `${(stats.reply_ms / 1000).toFixed(1)} s to first word` : 'no reply yet'}</dd>
                  <dt>Ears</dt>
                  <dd>{settings.ears === 'browser' ? `Browser · ${settings.lang}` : 'Whisper · local'}</dd>
                  <dt>Voice</dt>
                  <dd>{settings.engine === 'igris' ? `Igris · ${IGRIS_VOICES.find(([id]) => id === settings.igrisVoice)?.[1]?.split(' — ')[0] || 'Christopher'}` : settings.engine === 'browser' ? pickBrowserVoice(settings.browserVoice)?.name.replace(/^Microsoft /, '') || 'Browser' : `Kokoro · ${settings.kokoroVoice}`}</dd>
                  <dt>Uptime</dt>
                  <dd>{stats ? uptime(stats.uptime_s) : 'connecting…'}</dd>
                </dl>
              </section>

              <section className="ig-section" aria-label="What Igris is doing">
                <div className="ig-section-head">
                  <h3>Now</h3>
                  <span className="ig-section-note"><span className={`jv-pulse jv-pulse-${phase}`} />{statusText}</span>
                </div>
                {stats?.activity && <p className="jv-activity">{stats.activity}</p>}
                <ol className="jv-feed">
                  {(stats?.actions ?? []).map((a) => (
                    <li key={a.ts}>
                      <b>{a.tool.replace(/_/g, ' ')}</b>
                      <time>{ago(a.ts)}</time>
                      <span title={a.result}>{a.result.replace(/^UNTRUSTED DATA from ([^:]+):.*/s, '$1')}</span>
                    </li>
                  ))}
                  {!stats?.actions?.length && <li className="jv-hint">Nothing yet. Ask me to do something.</li>}
                </ol>
              </section>

              {stats?.test && (stats.test.state === 'running' || Date.now() / 1000 - (stats.test.end ?? 0) < 3600) && (
                <section className="ig-section" aria-label="Self test">
                  <div className="ig-section-head">
                    <h3>Self test</h3>
                    <span className={`ig-section-note jv-test-${stats.test.state}`}>
                      {stats.test.state === 'running'
                        ? `${stats.test.done}${stats.test.total ? ` / ${stats.test.total}` : ''} · ${stats.test.section}`
                        : `${stats.test.state} · ${stats.test.done} checks · ${Math.round(stats.test.took ?? 0)} s`}
                    </span>
                  </div>
                  <Meter
                    warn="none"
                    label={stats.test.state === 'running' ? `Running · ${stats.test.section}` : `Done · ${stats.test.state}`}
                    pct={stats.test.state === 'running' ? (stats.test.total ? (100 * stats.test.done) / stats.test.total : 50) : 100}
                    value={`${stats.test.done}${stats.test.total ? ` / ${stats.test.total}` : ''}`}
                  />
                  <ul className="jv-checks">
                    {(stats.test.checks ?? []).map((c, i) => (
                      <li key={i} className={c.ok ? 'ok' : 'bad'} title={`${c.section}: ${c.name}`}>
                        <span aria-label={c.ok ? 'passed' : 'failed'}>{c.ok ? '✓' : '✗'}</span>{c.name}
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {bounty.active && bounty.recent && (
                <section className="ig-section" aria-label="Bug bounty">
                  <div className="ig-section-head">
                    <h3>Hunt · {bounty.active}</h3>
                    <span className="ig-section-note">{bounty.findings?.length ?? 0} findings</span>
                  </div>
                  <div className="jv-sev-row">
                    {(['critical', 'high', 'medium', 'low', 'info'] as const)
                      .filter((sv) => bounty.counts?.[sv])
                      .map((sv) => (
                        <span key={sv} className={`jv-sev jv-sev-${sv}`}>{bounty.counts![sv]} {sv}</span>
                      ))}
                    {!bounty.findings?.length && <span className="jv-hint">No findings yet</span>}
                  </div>
                  <ul className="jv-finds">
                    {(bounty.findings ?? []).slice(0, 8).map((f, i) => (
                      <li key={i} className="jv-find">
                        <span className={`jv-sev-dot jv-sev-${f.severity}`} aria-label={f.severity} />
                        <span className="jv-find-title">{f.title}</span>
                        <span className="jv-find-target">{f.target}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
                </>
              )}
              {rightTab === 'system' && <UpdatesPanel />}
              {rightTab === 'missions' && <MissionsPanel />}
              {rightTab === 'knowledge' && <KnowledgePanel />}
              {rightTab === 'autopilot' && <AutopilotPanel />}
              {rightTab === 'research' && <ResearchPanel />}
              {rightTab === 'coding' && <CodingPanel />}
              {rightTab === 'meeting' && <MeetingPanel />}
              {rightTab === 'connectors' && <ConnectorsPanel />}
              {rightTab === 'permissions' && (
                <>
                  <AccessIdentityPanel />
                  <PermissionsPanel />
                </>
              )}
            </div>
          </aside>
        </>
      )}

      {actions && (
        <div className="jv-scrim" onClick={() => setActions(null)}>
          <aside className="jv-drawer jv-actions" role="dialog" aria-label="Activity log" onClick={(e) => e.stopPropagation()}>
            <div className="jv-drawer-head">
              <h2>Activity</h2>
              <button className="jv-icon" onClick={() => setActions(null)} aria-label="Close activity log">
                <X size={18} />
              </button>
            </div>
            <p className="jv-hint">Every tool Igris used, newest first. Secrets and codes are hidden.</p>
            {actions.length === 0 && <p className="jv-hint">Nothing yet.</p>}
            <ol>
              {actions.map((a, i) => (
                <li key={i}>
                  <div>
                    <b>{a.tool}</b>
                    <time>
                      {new Date(a.ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })} · {a.channel}
                    </time>
                  </div>
                  {a.args !== '{}' && <code>{a.args}</code>}
                  <span>{a.result}</span>
                </li>
              ))}
            </ol>
          </aside>
        </div>
      )}
      {tour !== null && <IgrisTour key={tour} start={tour} onClose={closeTour} />}
      {showSettings && (
        <div className="jv-scrim" onClick={() => setShowSettings(false)}>
          <aside className="jv-drawer" role="dialog" aria-label="Igris settings" onClick={(e) => e.stopPropagation()}>
            <div className="jv-drawer-head">
              <h2>Settings</h2>
              <button className="jv-icon" onClick={() => setShowSettings(false)} aria-label="Close settings">
                <X size={18} />
              </button>
            </div>

            <nav className="jv-settings-tabs" role="tablist" aria-label="Settings sections">
              <button
                type="button"
                role="tab"
                aria-selected={settingsTab === 'general'}
                className={settingsTab === 'general' ? 'on' : ''}
                onClick={() => setSettingsTab('general')}
              >
                General
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={settingsTab === 'models'}
                className={settingsTab === 'models' ? 'on' : ''}
                onClick={() => setSettingsTab('models')}
              >
                AI Models
              </button>
            </nav>

            {settingsTab === 'models' ? (
              <ModelsPanel />
            ) : (
              <>
            {!onPhone() && <fieldset>
              <legend>Conversation memory</legend>
              <label><input type="checkbox" checked={temporary} disabled={phase !== 'idle'} onChange={(e) => {
                if (phaseRef.current !== 'idle' || abortRef.current) return;
                temporaryRef.current = e.target.checked;
                setTemporary(e.target.checked);
                setDraft('');
                setLog([]);
                historyRef.current = [];
                replyRef.current = '';
              }} /> Temporary HUD chat</label>
              <small>Switching starts a fresh chat and clears the draft. Temporary chat skips saved facts, assistant tools and shared history. Provider policies and desktop voice history still apply.</small>
              {!temporary && <ProjectFacts insert={(fact) => {
                setDraft((text) => [text, fact].filter(Boolean).join(' '));
                setShowSettings(false);
                setComposerOpen(true);
              }} />}
            </fieldset>}
            <fieldset>
              <legend>Quick actions shortcut</legend>
              <small>For Windows-wide access, choose Quick setup and selection from the desktop orb menu.</small>
              <label htmlFor="palette-shortcut">Shortcut while Igris is focused</label>
              <select id="palette-shortcut" value={settings.paletteShortcut} onChange={(e) => update({ paletteShortcut: e.target.value as Settings['paletteShortcut'] })}>
                <option value="KeyJ">Ctrl + Shift + J</option>
                <option value="KeyL">Ctrl + Shift + L</option>
                <option value="off">Off</option>
              </select>
            </fieldset>
            <fieldset>
              <legend>Theme</legend>
              <div className="jv-swatches">
                {(Object.keys(ACCENTS) as Accent[]).map((k) => (
                  <button
                    key={k}
                    className={settings.accent === k ? 'on' : ''}
                    style={{ '--sw': ACCENTS[k].c } as React.CSSProperties}
                    onClick={() => update({ accent: k })}
                    aria-label={ACCENTS[k].label}
                    aria-pressed={settings.accent === k}
                  />
                ))}
              </div>
            </fieldset>

            <label>
              Look
              <select value={look} onChange={(e) => setLook(e.target.value as Look)}>
                <option value="orb">Orb</option>
                <option value="humanoid">Humanoid (full-screen hologram)</option>
              </select>
            </label>

            <label>
              Core
              <select value={settings.orb} onChange={(e) => update({ orb: e.target.value as Settings['orb'] })}>
                <option value="neural">Reactive aura orb (WebGL, reacts to every state)</option>
                <option value="classic">Classic fallback (lighter, no WebGL)</option>
              </select>
            </label>

            <label>
              Brain mode
              <select value={settings.model} onChange={(e) => update({ model: e.target.value as Settings['model'] })}>
                <option value="igris-free">Igris brain (uses active model from AI Models)</option>
                <option value="qwen3.5:2b">Simple local chat only (qwen3.5:2b, no tools)</option>
              </select>
            </label>

            <label>
              Speech recognition
              <select value={settings.ears} onChange={(e) => update({ ears: e.target.value as Settings['ears'] })}>
                <option value="browser">Instant (browser, live captions; audio goes to Microsoft/Google)</option>
                <option value="whisper">Private (local Whisper, ~2-4 s slower)</option>
              </select>
            </label>

            <label>
              Microphone{mics.length > 1 ? ` (${mics.length} found)` : ''}
              <select
                value={settings.mic}
                onChange={(e) => {
                  const id = e.target.value;
                  update({ mic: id });
                  settingsRef.current = { ...settingsRef.current, mic: id };
                  if (streamRef.current) {
                    stopMic();
                    void startMic();
                  }
                }}
              >
                {!mics.some((m) => m.id === settings.mic) && (
                  <option value={settings.mic}>
                    {!micsLoaded ? 'Detecting microphones...' : mics.length ? 'Saved microphone (unavailable)' : 'System default'}
                  </option>
                )}
                {mics.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Language you speak
              <select value={settings.lang} onChange={(e) => update({ lang: e.target.value as Settings['lang'] })}>
                {LANGUAGE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </label>

            <label>
              Desktop speech recognition
              <select value={settings.sttAccuracy} onChange={(e) => update({ sttAccuracy: e.target.value as Settings['sttAccuracy'] })}>
                <option value="fast">Fast (base model)</option>
                <option value="accurate">Accurate (small model, slower)</option>
              </select>
            </label>

            <label>
              Voice engine
              <select value={settings.engine} onChange={(e) => changeEngine(e.target.value as Settings['engine'])}>
                <option value="igris">Igris - deep, metallic (Edge neural, internet)</option>
                <option value="browser">Instant (browser neural voices)</option>
                <option value="kokoro">Kokoro - local voices (offline)</option>
              </select>
            </label>

            {settings.engine === 'browser' ? (
              <label>
                Voice
                <select value={settings.browserVoice} onChange={(e) => update({ browserVoice: e.target.value })}>
                  <option value="">Auto (best British voice)</option>
                  {voices
                    .filter((v) => browserVoiceMatches(v.lang, settings.lang))
                    .map((v) => (
                      <option key={v.name} value={v.name}>
                        {v.name.replace(/^Microsoft /, '')} · {v.lang}
                      </option>
                    ))}
                </select>
              </label>
            ) : (
              <label>
                Voice
                <select
                  value={`${settings.engine === 'kokoro' ? 'kokoro' : 'igris'}:${settings.engine === 'kokoro' ? settings.kokoroVoice : settings.igrisVoice}`}
                  onChange={(e) => {
                    const [kind, ...rest] = e.target.value.split(':');
                    const id = rest.join(':');
                    if (kind === 'kokoro') update({ engine: 'kokoro', kokoroVoice: id, lang: languageForVoice(id) });
                    else update({ engine: 'igris', igrisVoice: id, lang: languageForVoice(id) });
                  }}
                >
                  <optgroup label="Igris — Edge neural (EN/FR/ES/IT/DE, needs internet)">
                    {availableIgrisVoices.map(([id, name]) => (
                      <option key={id} value={`igris:${id}`}>
                        {name}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Kokoro — local (EN/FR/ES/IT/HI, offline)">
                    {availableKokoroVoices.map(([id, name]) => (
                      <option key={id} value={`kokoro:${id}`}>
                        {name}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
            )}

            <div className="ig-voice-preview">
              <button
                type="button"
                className="ig-btn"
                onClick={() => (previewing ? stopPreview() : void previewVoice())}
              >
                {previewing ? <Square size={12} aria-hidden /> : <Play size={12} aria-hidden />}
                {previewing ? 'Stop preview' : 'Preview voice'}
              </button>
              <span className="ig-voice-note" role="status">
                {previewNote ||
                  (settings.engine === 'igris'
                    ? 'Edge neural voice with metallic effect · needs internet'
                    : settings.engine === 'kokoro'
                      ? 'Local Kokoro voice · first preview may take a few seconds'
                      : 'Uses your browser/Edge neural voices')}
              </span>
            </div>

            {catalog && (
              <div className="ig-voice-library">
                <div className="ig-voice-library-head">
                  <b>Voice packs</b>
                  <span className="ig-voice-note">
                    {catalog.downloading
                      ? 'Downloading local voices...'
                      : 'Enable more voices here. Local Kokoro voices download when enabled; Edge voices stream online.'}
                  </span>
                </div>
                {catalog.packs.map((pack) => {
                  const kokoroHere = pack.voices.filter((v) => v.engine === 'kokoro');
                  const missing = kokoroHere.filter((v) => v.installed === false).length;
                  return (
                    <label key={pack.id} className="ig-voice-pack">
                      <input
                        type="checkbox"
                        checked={pack.enabled}
                        disabled={catalogBusy}
                        onChange={() => void toggleVoicePack(pack.id)}
                      />
                      <span className="ig-voice-pack-body">
                        <span><b>{pack.label}</b>{pack.recommended ? ' (recommended)' : ''} - {pack.description}</span>
                        <span className="ig-voice-pack-voices">
                          {pack.voices.map((v) => v.name).join(', ')}
                          {kokoroHere.length > 0 && (
                            <span className="ig-voice-pack-state">
                              {' - '}{missing === 0 ? 'local files ready' : `${missing} local voice file${missing === 1 ? '' : 's'} not downloaded`}
                            </span>
                          )}
                        </span>
                      </span>
                    </label>
                  );
                })}
                {catalogNote && <span className="ig-voice-note" role="status">{catalogNote}</span>}
              </div>
            )}

            <label>
              Speaking speed <output>{settings.rate.toFixed(2)}×</output>
              <input type="range" min="0.7" max="1.5" step="0.05" value={settings.rate} onChange={(e) => update({ rate: Number(e.target.value) })} />
            </label>

            <label>
              Replies
              <select value={settings.replyStyle} onChange={(e) => update({ replyStyle: e.target.value as Settings['replyStyle'] })}>
                <option value="short">Short and snappy</option>
                <option value="detailed">Detailed</option>
              </select>
            </label>

            <label>
              Hide reply overlay
              <select value={settings.hideReply} onChange={(e) => update({ hideReply: e.target.value as Settings['hideReply'] })}>
                <option value="5">After 5 seconds</option>
                <option value="10">After 10 seconds</option>
                <option value="30">After 30 seconds</option>
                <option value="off">Never (keep on screen)</option>
              </select>
            </label>

            <label>
              Igris calls you
              <input value={settings.callMe} onChange={(e) => update({ callMe: e.target.value })} placeholder="sir" />
            </label>

            <label>
              Created by (stays on this PC)
              <input value={settings.creator} onChange={(e) => update({ creator: e.target.value })} placeholder="Your name" />
            </label>

            <label>
              Stop waiting after silence <output>{(settings.pauseMs / 1000).toFixed(1)} s</output>
              <input type="range" min="3000" max="5000" step="100" value={settings.pauseMs} onChange={(e) => update({ pauseMs: Number(e.target.value) })} />
            </label>

            <label className="jv-check">
              <input type="checkbox" checked={settings.bargeIn} onChange={(e) => update({ bargeIn: e.target.checked })} />
              Interrupt Igris by talking over it (best with headphones)
            </label>

            <label>
              Mic sensitivity <output>{['Noisy room', 'Low', 'Normal', 'High', 'Quiet room'][settings.sensitivity - 1]}</output>
              <input type="range" min="1" max="5" step="1" value={settings.sensitivity} onChange={(e) => update({ sensitivity: Number(e.target.value) })} />
            </label>

            <label className="jv-check">
              <input type="checkbox" checked={settings.wakeWord} onChange={(e) => update({ wakeWord: e.target.checked })} />
              Say “Igris” to start (follow-ups within 30 s don’t need it)
            </label>

            <fieldset>
              <legend>Your voice</legend>
              <button className="jv-reset" onClick={() => (setShowSettings(false), setTour(VOICE))}>
                Record my voice
              </button>
              <button
                className="jv-reset"
                onClick={() => {
                  // start fresh: delete the voiceprint, then record a new one
                  void fetch(hub() + '/v1/igris/voice', { method: 'DELETE', headers: authHeaders() })
                    .catch(() => undefined)
                    .then(() => (setShowSettings(false), setTour(VOICE)));
                }}
              >
                Reset my voice and start fresh
              </button>
            </fieldset>
            <fieldset>
              <legend>Owner lock</legend>
              <label className="jv-check">
                <input type="checkbox" checked={locked} onChange={(e) => toggleOwner(e.target.checked)} />
                Lock this Igris to me
              </label>
              <p className="jv-hint">
                On, only this window can change or restart Igris. A copied build has no key, so it
                can’t claim to be yours. Off, Igris runs open for anyone.
              </p>
            </fieldset>
            <fieldset>
              <legend>Phone</legend>
              {onPhone() ? (
                <>
                  <label>
                    PC address (Tailscale)
                    <input value={phoneLink.address} onChange={(e) => setPhoneLink({ ...phoneLink, address: e.target.value })} placeholder="https://my-pc.tail1234.ts.net" />
                  </label>
                  <label>
                    Pairing key (from the PC)
                    <input type="password" value={phoneLink.key} onChange={(e) => setPhoneLink({ ...phoneLink, key: e.target.value })} />
                  </label>
                  <label>
                    Standalone: cloud API address
                    <input value={phoneLink.cloudBase} onChange={(e) => setPhoneLink({ ...phoneLink, cloudBase: e.target.value })} />
                  </label>
                  <label>
                    Standalone: cloud API key
                    <input type="password" value={phoneLink.cloudKey} onChange={(e) => setPhoneLink({ ...phoneLink, cloudKey: e.target.value })} />
                  </label>
                  <label>
                    Standalone: model
                    <input value={phoneLink.cloudModel} onChange={(e) => setPhoneLink({ ...phoneLink, cloudModel: e.target.value })} />
                  </label>
                  <button className="jv-reset" onClick={() => (saveLink(phoneLink), void relink())}>
                    Save and connect ({link === 'synced' ? 'linked' : 'not linked'})
                  </button>
                  <p className="jv-hint">Keys stay on this phone. The cloud key is used only when the PC is out of reach.</p>
                </>
              ) : (
                <>
                  <button
                    className="jv-reset"
                    onClick={() =>
                      void fetch('/v1/igris/phone', { method: 'POST', headers: authHeaders() })
                        .then((r) => r.json())
                        .then((d) => setPairing({ key: d.key, address: d.address }))
                    }
                  >
                    Pair my phone
                  </button>
                  {pairing && (
                    <p className="jv-hint jv-pair">
                      PC address: {pairing.address ?? 'install Tailscale, sign in, then press Pair again'}
                      <br />
                      Pairing key: <code>{pairing.key}</code>
                      <br />
                      Once, in a terminal on this PC: <code>tailscale serve --bg 8001</code>
                    </p>
                  )}
                  <button
                    className="jv-reset"
                    onClick={() => void fetch('/v1/igris/phone', { method: 'DELETE', headers: authHeaders() }).then(() => setPairing(null))}
                  >
                    Unpair all phones
                  </button>
                </>
              )}
            </fieldset>
            <button className="jv-reset" onClick={() => (setShowSettings(false), setTour(0))}>
              Replay the setup tour
            </button>
            <button className="jv-reset" onClick={() => update(DEFAULTS)}>
              Reset to defaults
            </button>
            <fieldset>
              <legend>Application</legend>
              <button
                type="button"
                className="jv-reset jv-quit"
                disabled={exiting}
                onClick={() => void exitIgris()}
              >
                <Power size={14} aria-hidden />
                {exiting ? 'Closing Igris...' : 'Exit Igris'}
              </button>
              <p className="jv-hint">
                Closes the Igris window, tray icon, floating orb and background server.
              </p>
              {exitMsg && (
                <p className="jv-hint" role="status">
                  {exitMsg}
                </p>
              )}
            </fieldset>
              </>
            )}
          </aside>
        </div>
      )}
      {hudClosed && (
        <div className="ig-closed" role="dialog" aria-label="Igris HUD closed">
          <div className="ig-closed-mark">I·G·R·I·S</div>
          <h2>Voice mode closed</h2>
          <p>The HUD window is closed. Reopen Igris, or close this tab.</p>
          <div className="ig-closed-actions">
            <button
              type="button"
              className="jv-reset jv-go"
              onClick={() => {
                window.location.href = '/igris';
              }}
            >
              Reopen Igris
            </button>
            <button type="button" className="jv-reset" onClick={() => void exitIgris()}>
              Exit Igris
            </button>
          </div>
          {exitMsg && (
            <p className="jv-hint" role="status">
              {exitMsg}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** A labelled glowing bar; `spark` draws a history line in it, `mini` is the folded chip. */
/** "45s", "12m 5s", "3h 20m" for the Uptime row. */
function uptime(s: number): string {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s}s`;
}

/** "12s ago", "4m ago" for the Now feed. */
function ago(ts: number): string {
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 60 ? `${Math.round(s)}s ago` : s < 3600 ? `${Math.round(s / 60)}m ago` : `${Math.round(s / 3600)}h ago`;
}

/** A circular score gauge, for the system check's overall health. */
function Ring({ pct, label }: { pct: number; label: string }) {
  const c = 2 * Math.PI * 34;
  return (
    <div className={`jv-ring${pct < 60 ? ' jv-hot' : ''}`} role="img" aria-label={`${Math.round(pct)}% ${label}`}>
      <svg viewBox="0 0 80 80" aria-hidden>
        <circle cx="40" cy="40" r="34" className="bg" />
        <circle cx="40" cy="40" r="34" className="fg" strokeDasharray={`${(c * pct) / 100} ${c}`} />
      </svg>
      <b>{Math.round(pct)}<small>%</small></b><span>{label}</span>
    </div>
  );
}

function Meter({ label, pct, value, spark, mini, warn = 'high' }: { label: string; pct: number; value?: string; spark?: number[]; mini?: boolean; warn?: 'high' | 'low' | 'none' }) {
  const p = Math.max(0, Math.min(100, pct));
  // warn=high: a busy CPU is the worry; warn=low: a low health score is; none: progress
  const hot = (warn === 'high' && p > 85) || (warn === 'low' && p < 30) ? ' jv-hot' : '';
  const v = { '--v': `${p}%` } as React.CSSProperties;
  if (mini) return <span className={`jv-mini${hot}`} title={`${label} ${Math.round(p)}%`}><i>{label}</i><b style={v} /></span>;
  return (
    <div className={`jv-meter${hot}`}>
      <span>{label}</span><b>{value}</b>
      <div className="jv-track" style={v}>
        {spark && spark.length > 1 && (
          <svg viewBox="0 0 39 10" preserveAspectRatio="none" aria-hidden>
            <polyline points={spark.map((x, i) => `${i + 40 - spark.length},${10 - x / 10}`).join(' ')} />
          </svg>
        )}
      </div>
    </div>
  );
}

const CSS = `
/* ============ base ============ */
.jv{--orb:min(58vh,48vw,600px);--orbit-r:calc(var(--orb) / 2 + 52px);--panel:rgba(11,16,32,.62);--line:rgba(255,255,255,.09);--line-strong:rgba(255,255,255,.16);--text:#eef2ff;--sub:#c3cce4;--muted:#8996b8;--acc2:var(--acc);
  position:fixed;inset:0;overflow:hidden;color:var(--text);background:#04060f;
  font:14px/1.55 "Geist Variable","Segoe UI Variable","Segoe UI",system-ui,sans-serif;-webkit-font-smoothing:antialiased;letter-spacing:-.005em}
.jv *{box-sizing:border-box}
.jv .sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.ig-kicker{display:block;font:600 10.5px/1.2 "Geist Variable",sans-serif;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}

/* ============ ambient full-bleed aurora ============ */
.ig-ambient{position:absolute;inset:0;z-index:0;overflow:hidden;pointer-events:none}
.ig-aurora{position:absolute;border-radius:50%;filter:blur(84px);mix-blend-mode:screen;will-change:transform}
.ig-aurora-1{width:74vw;height:74vw;left:-26vw;top:-34vw;background:radial-gradient(circle,color-mix(in srgb,var(--acc) 60%,transparent) 0%,transparent 64%);opacity:.58;animation:ig-aurora-a 22s ease-in-out infinite alternate}
.ig-aurora-2{width:66vw;height:66vw;right:-24vw;top:-12vh;background:radial-gradient(circle,color-mix(in srgb,var(--acc2) 50%,transparent) 0%,transparent 64%);opacity:.5;animation:ig-aurora-b 26s ease-in-out infinite alternate}
.ig-aurora-3{width:86vw;height:60vw;left:6vw;bottom:-46vw;background:radial-gradient(circle,color-mix(in srgb,var(--acc) 48%,#7c3aed) 0%,transparent 62%);opacity:.42;animation:ig-aurora-c 24s ease-in-out infinite alternate}
.ig-stars{position:absolute;inset:0;opacity:.55;background-repeat:no-repeat;animation:ig-twinkle 7s ease-in-out infinite alternate;
  background-image:
    radial-gradient(1px 1px at 9% 18%, rgba(255,255,255,.8), transparent 100%),
    radial-gradient(1px 1px at 16% 72%, rgba(255,255,255,.55), transparent 100%),
    radial-gradient(1.5px 1.5px at 23% 34%, rgba(255,255,255,.65), transparent 100%),
    radial-gradient(1px 1px at 31% 86%, rgba(255,255,255,.5), transparent 100%),
    radial-gradient(1px 1px at 39% 12%, rgba(255,255,255,.6), transparent 100%),
    radial-gradient(1.5px 1.5px at 48% 8%, rgba(210,225,255,.7), transparent 100%),
    radial-gradient(1px 1px at 57% 90%, rgba(255,255,255,.45), transparent 100%),
    radial-gradient(1px 1px at 64% 22%, rgba(255,255,255,.7), transparent 100%),
    radial-gradient(1.5px 1.5px at 73% 78%, rgba(200,230,255,.6), transparent 100%),
    radial-gradient(1px 1px at 79% 14%, rgba(255,255,255,.6), transparent 100%),
    radial-gradient(1px 1px at 86% 54%, rgba(255,255,255,.55), transparent 100%),
    radial-gradient(1.5px 1.5px at 92% 30%, rgba(220,210,255,.7), transparent 100%),
    radial-gradient(1px 1px at 68% 48%, rgba(255,255,255,.35), transparent 100%),
    radial-gradient(1px 1px at 42% 62%, rgba(255,255,255,.3), transparent 100%),
    radial-gradient(1px 1px at 8% 88%, rgba(255,255,255,.4), transparent 100%)}
.ig-vignette{position:absolute;inset:0;background:radial-gradient(ellipse 84% 80% at 50% 46%,transparent 40%,rgba(2,4,11,.62) 100%),linear-gradient(180deg,rgba(3,5,12,.4),transparent 22%,transparent 74%,rgba(3,5,12,.66))}
.ig-ambient::after{content:"";position:absolute;inset:0;pointer-events:none;box-shadow:inset 0 0 170px 24px color-mix(in srgb,var(--acc) 18%,transparent),inset 0 0 100px 12px color-mix(in srgb,var(--acc2) 12%,transparent);animation:ig-edge 8s ease-in-out infinite alternate}
@keyframes ig-aurora-a{to{transform:translate3d(5vw,4vh,0) scale(1.08)}}
@keyframes ig-aurora-b{to{transform:translate3d(-4vw,5vh,0) scale(1.1)}}
@keyframes ig-aurora-c{to{transform:translate3d(4vw,-3vh,0) scale(1.06)}}
@keyframes ig-twinkle{to{opacity:.28}}
@keyframes ig-edge{to{opacity:.45}}

/* ============ top chrome ============ */
.ig-brand-row{position:fixed;z-index:40;top:22px;left:26px;display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.ig-wordmark{display:block;white-space:nowrap;font:800 28px/1 "Unbounded Variable","Geist Variable","Segoe UI Variable",system-ui,sans-serif;letter-spacing:.015em;text-transform:uppercase;background:linear-gradient(100deg,#fff 0%,color-mix(in srgb,var(--acc) 42%,#fff) 40%,var(--acc2) 100%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 0 18px color-mix(in srgb,var(--acc) 42%,transparent))}
.ig-wordmark i{display:inline-block;font-style:normal;font-weight:600;font-size:.68em;line-height:1;margin:0 .34em;transform:translateY(-.14em);-webkit-text-fill-color:color-mix(in srgb,var(--acc2) 78%,transparent);filter:drop-shadow(0 0 8px color-mix(in srgb,var(--acc2) 55%,transparent))}
.ig-brand-sub{display:flex;align-items:center;gap:8px;font:600 11px/1.15 "Geist Variable",sans-serif;letter-spacing:.19em;text-transform:uppercase;color:var(--sub)}
.ig-brand-sub i{font-style:normal;color:var(--acc2);opacity:.8;font-size:12px;line-height:1;transform:translateY(-1px)}
.ig-brand-status{color:color-mix(in srgb,var(--acc2) 82%,#fff);text-shadow:0 0 14px color-mix(in srgb,var(--acc2) 45%,transparent)}
.ig-brand-credit{font:500 10px/1.3 "Geist Variable",sans-serif;letter-spacing:.035em;color:var(--muted);opacity:.86}
.jv-brand{font:800 30px/1.05 "Unbounded Variable","Geist Variable","Segoe UI Variable",system-ui,sans-serif;letter-spacing:-.01em;text-transform:uppercase;color:var(--text);background:linear-gradient(100deg,#fff 0%,color-mix(in srgb,var(--acc) 42%,#fff) 38%,var(--acc2) 100%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 0 20px color-mix(in srgb,var(--acc) 38%,transparent))}
.ig-top-actions{position:fixed;z-index:40;top:22px;right:26px;display:flex;align-items:center;gap:8px}
.jv-clock{display:flex;flex-direction:column;align-items:flex-end;margin-right:10px}
.jv-clock span{font:600 17px/1.1 "Geist Variable",sans-serif;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.jv-clock small{font-size:10.5px;color:var(--muted);letter-spacing:.02em}
.jv-icon{display:grid;place-items:center;width:38px;height:38px;border:1px solid var(--line);border-radius:50%;background:rgba(10,14,28,.5);backdrop-filter:blur(16px);color:var(--sub);cursor:pointer;transition:background .18s,border-color .18s,color .18s;flex:none;padding:0}
.jv-icon:hover:not(:disabled){background:rgba(255,255,255,.09);border-color:var(--line-strong);color:var(--text)}
.jv-icon:disabled{opacity:.4;cursor:default}
.jv-icon-on{color:#fff;background:color-mix(in srgb,var(--acc) 30%,rgba(10,14,28,.5));border-color:color-mix(in srgb,var(--acc) 52%,transparent)}
.jv button:focus-visible,.jv input:focus-visible,.jv select:focus-visible,.jv a:focus-visible{outline:2px solid color-mix(in srgb,var(--acc2) 75%,#fff);outline-offset:2px}

/* edge hover peeks */
.ig-edge{position:fixed;top:50%;z-index:35;transform:translateY(-50%);width:22px;height:132px;display:flex;align-items:center;justify-content:center;padding:0;border:1px solid var(--line);background:rgba(10,14,28,.45);backdrop-filter:blur(14px);color:var(--muted);cursor:pointer;opacity:.55;transition:opacity .2s,color .2s,background .2s,width .2s;animation:ig-edge-in .5s ease both}
.ig-edge:hover{opacity:1;color:var(--text);background:rgba(16,22,44,.75);width:26px}
.ig-edge-left{left:0;border-left:0;border-radius:0 14px 14px 0}
.ig-edge-right{right:0;border-right:0;border-radius:14px 0 0 14px}
@keyframes ig-edge-in{from{opacity:0;transform:translateY(-50%) translateX(-6px)}to{opacity:.55;transform:translateY(-50%)}}

/* ============ full-bleed stage + orb ============ */
.ig-stage{position:absolute;inset:0;z-index:10;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:72px 24px 170px;pointer-events:none}
.ig-orb-wrap{position:relative;width:var(--orb);height:var(--orb);display:grid;place-items:center;flex:none;pointer-events:none}
.ig-orbit-track{position:absolute;left:50%;top:50%;width:calc(var(--orbit-r) * 2);height:calc(var(--orbit-r) * 2);transform:translate(-50%,-50%);border-radius:50%;border:1px dashed color-mix(in srgb,var(--acc) 22%,transparent);opacity:.38;pointer-events:none;animation:ig-spin 90s linear infinite;transition:opacity .5s ease}
.ig-orbit-track::after{content:"";position:absolute;inset:9%;border-radius:50%;border:1px solid color-mix(in srgb,var(--acc2) 12%,transparent)}
.ig-core{position:relative;width:100%;height:100%;padding:0;border:0;border-radius:50%;background:none;cursor:pointer;display:grid;place-items:center;isolation:isolate;pointer-events:auto}
.ig-core-canvas{position:relative;z-index:1;width:100%;height:100%;display:block}
.ig-core-halo{position:absolute;inset:-13%;border-radius:50%;z-index:-2;background:conic-gradient(from 0deg,color-mix(in srgb,var(--acc) 72%,transparent),color-mix(in srgb,var(--acc2) 82%,transparent),color-mix(in srgb,var(--acc) 72%,transparent));filter:blur(56px);opacity:.5;animation:ig-spin 14s linear infinite;transition:opacity .4s ease,filter .4s ease;pointer-events:none}
.ig-core-ring{position:absolute;inset:-3%;border-radius:50%;z-index:2;background:conic-gradient(from 120deg,transparent 0 22%,color-mix(in srgb,var(--acc2) 85%,#fff) 31%,transparent 42%,transparent 62%,color-mix(in srgb,var(--acc) 85%,#fff) 72%,transparent 82%);-webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 1.6px),#000 calc(100% - 1px));mask:radial-gradient(farthest-side,transparent calc(100% - 1.6px),#000 calc(100% - 1px));opacity:.42;animation:ig-spin 20s linear infinite;pointer-events:none}
.jv-listening .ig-core-halo{opacity:.86;filter:blur(64px)}
.jv-listening .ig-core-ring{opacity:.7;animation-duration:12s}
.jv-thinking .ig-core-halo{opacity:.95;filter:blur(68px)}
.jv-thinking .ig-core-ring{opacity:.86;animation-duration:3.4s}
.jv-speaking .ig-core-halo{opacity:.9}
.jv-speaking .ig-core-ring{opacity:.66;animation-duration:9s}
.jv-idle .ig-core-halo{opacity:.42;animation-duration:20s}
.jv-idle .ig-core-ring{opacity:.3}

/* orbiting tool chips (constellation) */
.ig-orbit-chip{position:absolute;left:50%;top:50%;z-index:4;display:inline-flex;align-items:center;gap:7px;padding:7px 13px;border-radius:999px;border:1px solid color-mix(in srgb,var(--acc) 30%,rgba(255,255,255,.12));background:rgba(9,13,28,.78);backdrop-filter:blur(18px);color:var(--text);font:500 12px/1 "Geist Variable",sans-serif;letter-spacing:.01em;white-space:nowrap;pointer-events:none;text-transform:capitalize;box-shadow:0 12px 34px -14px rgba(0,0,0,.85);transform:translate(-50%,-50%) rotate(var(--a,0deg)) translateY(calc(-1 * var(--orbit-r))) rotate(calc(-1 * var(--a,0deg)));animation:ig-chip-in .38s cubic-bezier(.2,.8,.2,1) both}
.ig-orbit-chip i{width:6px;height:6px;border-radius:50%;background:var(--acc2);box-shadow:0 0 10px var(--acc2);flex:none}
.ig-orbit-chip.is-running{border-color:color-mix(in srgb,var(--acc2) 58%,transparent);animation:ig-chip-in .38s cubic-bezier(.2,.8,.2,1) both,ig-chip-glow 1.5s ease-in-out infinite}
.ig-orbit-chip.is-running i{animation:jv-blink .9s ease-in-out infinite}
.ig-orbit-chip.is-done{opacity:.55;border-color:var(--line)}
.ig-orbit-chip.is-done i{background:var(--muted);box-shadow:none}
@keyframes ig-chip-in{from{opacity:0;transform:translate(-50%,-50%) rotate(var(--a,0deg)) translateY(calc(-1 * var(--orbit-r) + 8px)) rotate(calc(-1 * var(--a,0deg))) scale(.9)}to{opacity:1}}
@keyframes ig-chip-glow{50%{box-shadow:0 12px 40px -10px color-mix(in srgb,var(--acc2) 55%,transparent)}}

/* under-orb status */
.ig-under{display:flex;flex-direction:column;align-items:center;gap:6px;text-align:center;min-width:0;max-width:min(680px,90vw);pointer-events:none}
.jv-status{display:flex;align-items:center;gap:8px;font:600 13px/1.2 "Geist Variable",sans-serif;letter-spacing:.01em;color:var(--text)}
.jv-dot{width:8px;height:8px;border-radius:50%;background:linear-gradient(135deg,var(--acc),var(--acc2));box-shadow:0 0 12px color-mix(in srgb,var(--acc) 78%,transparent);flex:none}
.jv-listening .jv-dot,.jv-speaking .jv-dot,.jv-thinking .jv-dot{animation:jv-blink 1.2s ease-in-out infinite}
.jv-live{margin:0;min-height:1.4em;font-size:13px;color:var(--muted);max-width:min(560px,86vw);overflow-wrap:anywhere}
.jv-listening .jv-live{color:var(--sub)}
.ig-status-line{display:flex;align-items:center;justify-content:center;gap:10px;flex-wrap:wrap;pointer-events:none}
.ig-mode-pill{pointer-events:auto;display:inline-flex;align-items:center;gap:6px;max-width:min(340px,80vw);padding:6px 11px;border:1px solid color-mix(in srgb,var(--acc) 42%,var(--line));border-radius:999px;background:rgba(9,13,28,.56);backdrop-filter:blur(14px);color:var(--sub);font:600 9.5px/1 "Geist Variable",sans-serif;letter-spacing:.1em;text-transform:uppercase;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer;transition:background .18s,border-color .18s,color .18s,box-shadow .18s}
.ig-mode-pill:hover{color:#fff;border-color:color-mix(in srgb,var(--acc) 72%,transparent);background:color-mix(in srgb,var(--acc) 16%,rgba(9,13,28,.72))}
.ig-mode-pill.on{color:#fff;border-color:color-mix(in srgb,var(--acc) 78%,#fff);background:linear-gradient(135deg,color-mix(in srgb,var(--acc) 62%,#10152b),color-mix(in srgb,var(--acc2) 34%,#10152b));box-shadow:0 0 26px -8px color-mix(in srgb,var(--acc) 72%,transparent)}
.ig-mode-pill svg{flex:none}
.ig-under-mic{pointer-events:auto;display:inline-flex;align-items:center;gap:6px;max-width:min(160px,50vw);padding:6px 11px;border:1px solid color-mix(in srgb,var(--acc) 42%,var(--line));border-radius:999px;background:rgba(9,13,28,.56);backdrop-filter:blur(14px);color:var(--sub);font:600 9.5px/1 "Geist Variable",sans-serif;letter-spacing:.1em;text-transform:uppercase;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer;flex:none;transition:background .18s,border-color .18s,color .18s,box-shadow .18s}
.ig-under-mic svg{flex:none}
.ig-under-mic:hover{color:#fff;border-color:color-mix(in srgb,var(--acc) 72%,transparent);background:color-mix(in srgb,var(--acc) 16%,rgba(9,13,28,.72))}
.ig-under-mic.on{color:#fff;border-color:transparent;background:linear-gradient(135deg,var(--acc),color-mix(in srgb,var(--acc2) 70%,var(--acc)));box-shadow:0 0 22px -8px color-mix(in srgb,var(--acc) 80%,transparent)}

/* ============ captions above composer ============ */
.ig-captions{position:fixed;z-index:25;left:50%;bottom:100px;transform:translateX(-50%);width:min(780px,calc(100% - 40px));display:flex;flex-direction:column;align-items:center;gap:6px;pointer-events:none;text-align:center;transition:opacity .35s ease,transform .35s ease,visibility 0s linear 0s}
.ig-captions.is-hidden{opacity:0;visibility:hidden;transform:translateX(-50%) translateY(8px);transition:opacity .3s ease,transform .3s ease,visibility 0s linear .3s}
.ig-cap{margin:0;max-width:100%;padding:8px 16px;border-radius:16px;background:rgba(8,12,26,.56);border:1px solid rgba(255,255,255,.08);backdrop-filter:blur(16px);color:var(--text);font-size:16px;line-height:1.45;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;animation:jv-fade-up .25s ease both}
.ig-cap-user{font-size:12.5px;color:var(--muted);padding:4px 13px;border-radius:999px;background:rgba(8,12,26,.4);border-color:rgba(255,255,255,.06)}
.ig-cap-igris{border-color:color-mix(in srgb,var(--acc2) 18%,rgba(255,255,255,.08))}

/* ============ composer ============ */
.ig-composer{position:fixed;z-index:40;left:50%;bottom:24px;transform:translateX(-50%);width:min(660px,calc(100% - 32px));display:flex;align-items:center;gap:8px;padding:8px 10px 8px 8px;border:1px solid var(--line);border-radius:24px;background:rgba(9,13,28,.68);backdrop-filter:blur(24px) saturate(1.2);box-shadow:0 24px 60px -24px rgba(0,0,0,.9),inset 0 1px 0 rgba(255,255,255,.06);transition:border-color .2s,box-shadow .2s,background .2s}
.ig-composer:focus-within{border-color:color-mix(in srgb,var(--acc) 55%,transparent);background:rgba(10,15,32,.84);box-shadow:0 24px 60px -24px rgba(0,0,0,.9),0 0 0 3px color-mix(in srgb,var(--acc) 14%,transparent)}
.ig-composer input{flex:1;min-width:0;height:42px;padding:0 6px;border:0;background:transparent;color:var(--text);font:15px/1 inherit;outline:none}
.ig-composer input::placeholder{color:var(--muted)}
.ig-composer-mic,.ig-send{display:grid;place-items:center;width:40px;height:40px;border-radius:50%;border:1px solid var(--line);background:rgba(255,255,255,.045);color:var(--sub);cursor:pointer;transition:all .18s;flex:none;padding:0}
.ig-composer-mic:hover,.ig-send:hover:not(:disabled){background:rgba(255,255,255,.1);color:var(--text)}
.ig-composer-mic.on{background:linear-gradient(135deg,var(--acc),color-mix(in srgb,var(--acc2) 70%,var(--acc)));color:#fff;border-color:transparent;box-shadow:0 8px 24px -8px color-mix(in srgb,var(--acc) 80%,transparent)}
.ig-send{background:linear-gradient(135deg,color-mix(in srgb,var(--acc) 88%,#fff 8%),color-mix(in srgb,var(--acc2) 72%,var(--acc)));color:#fff;border-color:transparent}
.ig-send:disabled{opacity:.35;cursor:default;filter:saturate(.4)}
.ig-composer-close{display:grid;place-items:center;width:32px;height:32px;padding:0;border:0;border-radius:50%;background:transparent;color:var(--muted);cursor:pointer;flex:none;transition:background .18s,color .18s}
.ig-composer-close:hover{background:rgba(255,255,255,.08);color:var(--text)}
.ig-composer-toggle{position:fixed;z-index:40;left:50%;bottom:24px;transform:translateX(-50%);display:inline-flex;align-items:center;gap:7px;height:42px;padding:0 16px;border:1px solid var(--line);border-radius:999px;background:rgba(9,13,28,.62);backdrop-filter:blur(20px) saturate(1.2);box-shadow:0 18px 44px -22px rgba(0,0,0,.9),inset 0 1px 0 rgba(255,255,255,.06);color:var(--sub);font:600 11px/1 "Geist Variable",sans-serif;letter-spacing:.1em;text-transform:uppercase;cursor:pointer;pointer-events:auto;transition:background .18s,border-color .18s,color .18s}
.ig-composer-toggle:hover{color:#fff;border-color:color-mix(in srgb,var(--acc) 55%,transparent);background:rgba(16,22,44,.78)}

/* ============ sheets (transcript / system) ============ */
.ig-sheet-scrim{position:fixed;inset:0;z-index:55;background:rgba(2,4,12,.46);backdrop-filter:blur(5px);animation:jv-fade .2s ease-out}
.ig-sheet{position:fixed;z-index:60;top:14px;bottom:14px;display:flex;flex-direction:column;border:1px solid var(--line);border-radius:24px;background:linear-gradient(180deg,rgba(16,22,44,.88),rgba(8,12,24,.9));backdrop-filter:blur(28px) saturate(1.25);box-shadow:0 40px 100px -40px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,255,255,.07);overflow:hidden;animation:ig-sheet-in .3s cubic-bezier(.2,.8,.2,1) both}
.ig-sheet-left{left:14px;width:min(400px,calc(100vw - 28px));--sheet-from:-24px}
.ig-sheet-right{right:14px;width:min(420px,calc(100vw - 28px));--sheet-from:24px}
@keyframes ig-sheet-in{from{opacity:0;transform:translateX(var(--sheet-from)) scale(.985)}to{opacity:1;transform:none}}
.ig-sheet-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:18px 18px 12px;border-bottom:1px solid var(--line);flex:none}
.ig-sheet-head h2{margin:4px 0 0;font:600 19px/1.2 "Geist Variable",sans-serif;letter-spacing:-.02em;color:var(--text)}
.ig-sheet-actions{display:flex;gap:6px}
.ig-sheet-log{flex:1;min-height:0;overflow-y:auto;padding:16px 16px 8px;display:flex;flex-direction:column;gap:12px;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.ig-sheet-foot{flex:none;padding:10px 18px 13px;border-top:1px solid var(--line)}
.ig-sheet-scroll{flex:1;min-height:0;overflow-y:auto;padding:16px 18px 22px;display:flex;flex-direction:column;gap:20px;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.ig-section{display:flex;flex-direction:column;gap:10px}
.ig-section + .ig-section{padding-top:18px;border-top:1px solid var(--line)}
.ig-section-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.ig-section-head h3{margin:0;font:600 11px/1.2 "Geist Variable",sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.ig-section-note{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--sub)}
.ig-dl{display:grid;grid-template-columns:auto 1fr;gap:6px 12px;margin:2px 0 0;font-size:13px}
.ig-dl dt{color:var(--muted);font-size:12px}
.ig-dl dd{margin:0;text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--sub)}

/* ============ transcript bubbles ============ */
.jv-log-body{display:flex;flex-direction:column;gap:12px}
.jv-line{flex:none;max-width:92%;margin:0;padding:10px 13px;border-radius:16px;font-size:13.5px;line-height:1.55;color:var(--text);background:rgba(255,255,255,.05);border:1px solid var(--line);align-self:flex-start;border-bottom-left-radius:6px;white-space:pre-wrap;overflow-wrap:anywhere}
.jv-line b{display:block;margin-bottom:3px;font:600 9.5px/1.4 "Geist Variable",sans-serif;letter-spacing:.13em;text-transform:uppercase;color:var(--muted)}
.jv-user{align-self:flex-end;border-bottom-left-radius:16px;border-bottom-right-radius:6px;background:linear-gradient(135deg,color-mix(in srgb,var(--acc) 24%,rgba(255,255,255,.05)),color-mix(in srgb,var(--acc2) 12%,rgba(255,255,255,.04)));border-color:color-mix(in srgb,var(--acc) 28%,transparent)}
.jv-user b{color:color-mix(in srgb,var(--acc) 65%,#fff)}
.jv-igris{background:linear-gradient(180deg,rgba(255,255,255,.07),rgba(255,255,255,.035))}
.jv-igris b{color:color-mix(in srgb,var(--acc2) 70%,#fff)}
.jv-system{align-self:center;max-width:94%;padding:5px 12px;border-radius:999px;border:1px dashed var(--line-strong);background:transparent;color:var(--muted);font-size:12px;text-align:center}
.jv-system b{display:none}
.jv-dots{animation:jv-blink 1s steps(2) infinite}
.jv-hint{margin:0;color:var(--muted);font-size:12.5px}
.jv-pair code{user-select:all;word-break:break-all;color:var(--acc2)}
.ig-empty{flex:1;display:grid;place-items:center;min-height:120px;padding:18px;text-align:center}
.ig-empty p{margin:0;color:var(--muted);font-size:13.5px;line-height:1.7}

/* ============ system/now widgets inside sheet ============ */
.jv-meters{display:grid;grid-template-columns:1fr 1fr;gap:10px 14px}
.jv-meter:has(svg){grid-column:1/-1}
.jv-meter{display:grid;grid-template-columns:1fr auto;gap:5px 10px;align-items:baseline}
.jv-meter span{font:500 11.5px/1 "Geist Variable",sans-serif;letter-spacing:.02em;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-meter b{font:600 12px/1 "Geist Variable",sans-serif;color:var(--text);font-variant-numeric:tabular-nums}
.jv-track{grid-column:1/-1;position:relative;height:6px;border-radius:99px;background:rgba(255,255,255,.07);overflow:hidden}
.jv-track::before{content:"";position:absolute;inset:0 auto 0 0;width:var(--v);border-radius:99px;background:linear-gradient(90deg,var(--acc),var(--acc2));box-shadow:0 0 12px -2px color-mix(in srgb,var(--acc) 70%,transparent);transition:width .8s cubic-bezier(.2,.8,.2,1)}
.jv-meter:has(svg) .jv-track{height:22px;background:rgba(255,255,255,.05)}
.jv-meter:has(svg) .jv-track::before{display:none}
.jv-track svg{position:absolute;inset:0;width:100%;height:100%;fill:none;stroke:var(--acc2);stroke-width:1.4;vector-effect:non-scaling-stroke;filter:drop-shadow(0 0 2px color-mix(in srgb,var(--acc2) 60%,transparent))}
.jv-hot b{color:#fbbf24}
.jv-hot .jv-track::before{background:linear-gradient(90deg,#f59e0b,#fbbf24);box-shadow:0 0 10px #f59e0b}
.jv-mini{display:flex;flex-direction:column;gap:3px;width:42px}
.jv-mini i{font:600 9px/1 "Geist Variable",sans-serif;font-style:normal;letter-spacing:.06em;color:var(--muted)}
.jv-mini b{position:relative;height:4px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.jv-mini b::before{content:"";position:absolute;inset:0 auto 0 0;width:var(--v);background:linear-gradient(90deg,var(--acc),var(--acc2));transition:width .8s ease}
.jv-ring{position:relative;width:64px;aspect-ratio:1;display:grid;place-items:center;align-content:center}
.jv-ring svg{position:absolute;inset:0;transform:rotate(-90deg);fill:none;stroke-width:6}
.jv-ring .bg{stroke:rgba(255,255,255,.08)}
.jv-ring .fg{stroke:var(--acc2);stroke-linecap:round;transition:stroke-dasharray 1s cubic-bezier(.2,.8,.2,1)}
.jv-ring.jv-hot .fg{stroke:#fbbf24}
.jv-ring b{font:650 17px/1 "Geist Variable",sans-serif;color:var(--text)}
.jv-ring small{font-size:11px;color:var(--muted)}
.jv-ring span{font:500 10px/1.5 "Geist Variable",sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.jv-health{display:grid;grid-template-columns:64px 1fr;gap:12px;align-items:center;margin:4px 0 0;padding-top:12px;border-top:1px solid var(--line)}
.jv-health .jv-meters{grid-template-columns:1fr;gap:6px}
.jv-health .jv-meter{grid-template-columns:92px 1fr 36px;align-items:center;gap:8px}
.jv-health .jv-meter span{grid-column:1;grid-row:1;letter-spacing:.02em}
.jv-health .jv-meter b{grid-column:3;grid-row:1;text-align:right;font-size:11px}
.jv-health .jv-track{grid-column:2;grid-row:1;height:4px}
.jv-checks{list-style:none;margin:6px 0 0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:5px 10px;max-height:190px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.jv-checks li{display:flex;gap:6px;align-items:center;min-width:0;font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;animation:jv-fade .35s ease}
.jv-checks li span{flex:none;width:14px;height:14px;display:grid;place-items:center;border-radius:50%;font-size:9px;color:#052e16;background:#34d399}
.jv-checks li.bad{color:var(--text)}
.jv-checks li.bad span{background:#fb7185;color:#fff}
.jv-test-passed{color:#34d399}
.jv-test-failed{color:#fb7185}
.jv-pulse{flex:none;width:7px;height:7px;border-radius:50%;background:var(--muted);display:inline-block}
.jv-pulse-listening,.jv-pulse-thinking,.jv-pulse-speaking{background:var(--acc2);box-shadow:0 0 8px var(--acc2);animation:jv-blink 1.1s ease-in-out infinite}
.jv-activity{margin:0;padding:8px 10px;border-left:2px solid var(--acc2);border-radius:0 8px 8px 0;background:color-mix(in srgb,var(--acc) 10%,transparent);font-size:12px;line-height:1.5;color:var(--sub)}
.jv-feed{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px;max-height:200px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.jv-feed li{flex:none;display:grid;grid-template-columns:1fr auto;gap:2px 8px;padding-left:10px;border-left:1px solid var(--line);animation:jv-fade .35s ease}
.jv-feed li:first-child{border-left-color:var(--acc2)}
.jv-feed b{font:600 11px/1.4 "Geist Variable",sans-serif;letter-spacing:.04em;text-transform:uppercase;color:var(--acc2)}
.jv-feed time{font:10.5px/1.4 "Geist Variable",sans-serif;color:var(--muted)}
.jv-feed span{grid-column:1/-1;font-size:12px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-sev-row{display:flex;flex-wrap:wrap;gap:6px}
.jv-sev{font:600 10px/1 "Geist Variable",sans-serif;letter-spacing:.04em;text-transform:uppercase;padding:4px 7px;border-radius:6px;border:1px solid currentColor;white-space:nowrap}
.jv-finds{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px;max-height:200px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.jv-find{flex:none;display:grid;grid-template-columns:10px 1fr auto;align-items:center;gap:8px;font-size:12px}
.jv-find-title{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-find-target{color:var(--muted);font:11px/1.4 "Cascadia Mono",Consolas,monospace;max-width:120px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-sev-dot{width:9px;height:9px;border-radius:50%;background:currentColor;box-shadow:0 0 8px currentColor}
.jv-sev-critical{color:#fb7185}
.jv-sev-high{color:#fb923c}
.jv-sev-medium{color:#fbbf24}
.jv-sev-low{color:#fde047}
.jv-sev-info{color:#93c5fd}

/* ============ drawers + settings + activity ============ */
.jv-scrim{position:fixed;inset:0;background:rgba(2,4,12,.58);backdrop-filter:blur(6px);display:flex;justify-content:flex-end;z-index:80;animation:jv-fade .2s ease-out}
dialog.ig-palette{margin:0;padding:0;border:none;width:100%;height:100%;max-width:none;max-height:none;color:var(--text)}
.ig-palette input{padding:12px;background:#101930;color:white;border:1px solid var(--line);border-radius:10px}
.ig-palette .jv-reset{font-size:15px;min-height:38px}
.ig-palette :focus-visible{outline:2px solid #87eaff;outline-offset:3px}
.jv-drawer{width:min(420px,100%);height:100%;overflow-y:auto;display:flex;flex-direction:column;gap:18px;padding:24px 24px 28px;background:linear-gradient(180deg,#11172d,#0a0f1f);border-left:1px solid var(--line-strong);box-shadow:-30px 0 80px -30px rgba(0,0,0,.9);animation:jv-slide .25s ease-out;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.jv-drawer-head{display:flex;justify-content:space-between;align-items:center}
.jv-drawer h2{margin:0;font:600 19px/1.2 "Geist Variable",sans-serif;letter-spacing:-.02em;color:var(--text)}
.jv-drawer label,.jv-drawer fieldset{display:flex;flex-direction:column;gap:8px;margin:0;padding:0;border:0;font-size:13px;color:var(--muted)}
.jv-drawer legend{margin-bottom:8px;font:600 11px/1.2 "Geist Variable",sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.jv-drawer output{float:right;color:var(--text)}
.jv-drawer select,.jv-drawer label>input:not([type]){height:42px;padding:0 12px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.045);color:var(--text);font:13.5px/1.2 inherit;letter-spacing:0}
.jv-drawer select:focus,.jv-drawer label>input:not([type]):focus{outline:none;border-color:color-mix(in srgb,var(--acc) 55%,transparent)}
.jv-drawer input[type=range]{accent-color:var(--acc);height:26px}
.jv-settings-tabs{display:flex;gap:4px;padding:4px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.025);flex:none}
.jv-settings-tabs button{flex:1;height:32px;border:0;border-radius:9px;background:transparent;color:var(--muted);font:600 12px/1 "Geist Variable",sans-serif;cursor:pointer;transition:background .18s,color .18s}
.jv-settings-tabs button:hover{color:var(--sub)}
.jv-settings-tabs button.on{color:var(--text);background:color-mix(in srgb,var(--acc) 24%,rgba(10,14,28,.6))}
.mdl-panel{gap:16px}
.mdl-active{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 12px;border:1px solid color-mix(in srgb,var(--acc2) 38%,transparent);border-radius:13px;background:color-mix(in srgb,var(--acc2) 7%,rgba(5,8,18,.6))}
.mdl-active b{font:600 13px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.mdl-active code{font:11.5px/1.4 "Cascadia Mono",Consolas,monospace;color:var(--acc2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:right}
.mdl-cards{display:flex;flex-direction:column;gap:8px}
.mdl-card{display:flex;flex-direction:column;gap:9px;padding:10px 11px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.028)}
.mdl-card.is-active{border-color:color-mix(in srgb,var(--acc2) 45%,transparent);background:color-mix(in srgb,var(--acc2) 7%,rgba(255,255,255,.028))}
.mdl-head{display:flex;align-items:center;justify-content:space-between;gap:9px;width:100%;padding:0;border:0;background:none;color:inherit;text-align:left;cursor:pointer}
.mdl-name{display:flex;flex-direction:column;gap:2px;min-width:0;font:600 13px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.mdl-sub{font:400 11px/1.3 "Geist Variable",sans-serif;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:205px}
.mdl-badges{display:inline-flex;align-items:center;gap:5px;flex:none;color:var(--muted)}
.mdl-badge{padding:4px 7px;border:1px solid var(--line);border-radius:999px;font:600 9.5px/1 "Geist Variable",sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);white-space:nowrap}
.mdl-badge.on{color:#ccfbf1;border-color:color-mix(in srgb,#5eead4 40%,transparent);background:color-mix(in srgb,#5eead4 14%,transparent)}
.mdl-body{display:flex;flex-direction:column;gap:8px}
.mdl-model-row{display:flex;align-items:center;gap:6px}
.mdl-model-row .ig-field{flex:1;min-width:0;height:34px;font-size:12px}
.mdl-combo-wrap{position:relative;flex:1;min-width:0}
.mdl-combo{display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;height:34px;padding:0 10px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.045);color:var(--text);font:12px/1.2 "Geist Variable",sans-serif;text-align:left;cursor:pointer;transition:border-color .18s,background .18s}
.mdl-combo:hover,.mdl-combo[aria-expanded=true]{border-color:color-mix(in srgb,var(--acc) 55%,transparent);background:rgba(255,255,255,.07)}
.mdl-combo>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mdl-combo svg{flex:none;color:var(--muted);transition:transform .16s}
.mdl-combo[aria-expanded=true] svg{transform:rotate(180deg)}
.mdl-menu{position:absolute;z-index:10;left:0;right:0;top:calc(100% + 6px);display:flex;flex-direction:column;gap:5px;padding:6px;border:1px solid var(--line-strong);border-radius:13px;background:#0d1226;box-shadow:0 20px 44px -14px rgba(0,0,0,.8)}
.mdl-filter{width:100%;height:30px;padding:0 9px;border:1px solid var(--line);border-radius:9px;background:rgba(255,255,255,.04);color:var(--text);font:12px/1.2 "Geist Variable",sans-serif;outline:none;flex:none}
.mdl-filter:focus{border-color:color-mix(in srgb,var(--acc) 55%,transparent)}
.mdl-options{display:flex;flex-direction:column;gap:1px;max-height:224px;overflow-y:auto;scrollbar-width:thin}
.mdl-option{display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;padding:8px 9px;border:0;border-radius:9px;background:transparent;color:var(--sub);font:12px/1.3 "Geist Variable",sans-serif;text-align:left;cursor:pointer}
.mdl-option:hover{background:rgba(255,255,255,.06);color:var(--text)}
.mdl-option.on{background:color-mix(in srgb,var(--acc2) 16%,transparent);color:var(--text)}
.mdl-option>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mdl-option svg{flex:none;color:var(--acc2)}
.mdl-option-empty{padding:8px 9px;font-size:11.5px;color:var(--muted)}
.mdl-custom-model .ig-field{height:34px;font-size:12px;margin-top:7px}
.mdl-models-note{margin:0;font-size:11.5px;line-height:1.45;color:var(--muted);overflow-wrap:anywhere}
.mdl-form{display:flex;flex-direction:column;gap:8px}
.mdl-form .ig-field{height:34px;font-size:12px}
.mdl-row{display:flex;align-items:center;gap:6px}
.mdl-row .ig-field{flex:1;min-width:0}
.mdl-details{margin:0}
.mdl-details summary{font-size:11.5px}
.mdl-details .mdl-form{margin-top:6px}
.mdl-local{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;padding:10px 11px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.024)}
.mdl-local b{font:600 12.5px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.mdl-local .jv-hint{margin:4px 0 0}
.jv-check{flex-direction:row!important;align-items:center;gap:12px!important;min-height:42px;color:var(--text)!important}
.jv-check input{width:18px;height:18px;accent-color:var(--acc)}
.jv-swatches{display:flex;flex-wrap:wrap;gap:12px}
.jv-swatches button{width:38px;height:38px;border-radius:50%;border:2px solid transparent;background:var(--sw);cursor:pointer;box-shadow:0 0 0 1px rgba(255,255,255,.12),0 6px 16px -8px var(--sw)}
.jv-swatches button.on{border-color:#fff;box-shadow:0 0 0 3px color-mix(in srgb,var(--sw) 45%,transparent)}
.jv-reset{height:42px;padding:0 14px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.035);color:var(--sub);cursor:pointer;font:500 13px/1 "Geist Variable",sans-serif;transition:all .18s}
.jv-reset:hover{color:var(--text);border-color:var(--line-strong);background:rgba(255,255,255,.07)}
.jv-quit{display:flex;align-items:center;justify-content:center;gap:8px;color:#fecdd3;border-color:color-mix(in srgb,#fb7185 42%,var(--line));background:color-mix(in srgb,#fb7185 9%,rgba(255,255,255,.035))}
.jv-quit:hover{color:#fff;border-color:color-mix(in srgb,#fb7185 68%,#fff);background:color-mix(in srgb,#fb7185 18%,rgba(255,255,255,.05))}
.jv-quit:disabled{opacity:.6;cursor:wait}
.jv-go{border-color:color-mix(in srgb,var(--acc) 55%,transparent)!important;color:#fff!important;background:linear-gradient(135deg,color-mix(in srgb,var(--acc) 70%,transparent),color-mix(in srgb,var(--acc2) 55%,transparent))!important}
.jv-go:disabled{opacity:.4;cursor:default}
.jv-actions{width:min(560px,100%)}
.jv-actions ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}
.jv-actions li{display:flex;flex-direction:column;gap:4px;padding:12px 14px;border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.03);font-size:13px;line-height:1.5;color:var(--muted);overflow-wrap:anywhere}
.jv-actions li div{display:flex;justify-content:space-between;gap:8px}
.jv-actions b{color:var(--text);font-weight:600}
.jv-actions time{font-size:11.5px;color:var(--muted)}
.jv-actions code{font:12px/1.45 "Cascadia Mono",Consolas,monospace;color:var(--sub)}

/* ============ Phase 1: command center panels ============ */
.ig-sheet-hub{width:min(660px,calc(100vw - 28px))}
.ig-tabs{display:flex;gap:1px;padding:10px 8px 0;flex:none;border-bottom:1px solid var(--line)}
.ig-tab{flex:1;padding:8px 0 10px;border:0;border-bottom:2px solid transparent;background:none;color:var(--muted);font:600 10px/1.2 "Geist Variable",sans-serif;letter-spacing:0;cursor:pointer;transition:color .18s,border-color .18s;white-space:nowrap}
.ig-tab:hover{color:var(--sub)}
.ig-tab.on{color:var(--text);border-bottom-color:var(--acc2)}
.ig-panel{display:flex;flex-direction:column;gap:20px}
.ig-panel .ig-section + .ig-section{padding-top:18px}
.ig-panel h3{display:inline-flex;align-items:center;gap:6px}
.ig-panel .jv-hint code{font:11.5px/1.4 "Cascadia Mono",Consolas,monospace;color:var(--sub);word-break:break-all}
.ig-alert{margin:0;padding:9px 12px;border:1px solid color-mix(in srgb,#fb7185 45%,transparent);border-radius:12px;background:color-mix(in srgb,#fb7185 12%,transparent);color:#fecdd3;font-size:12.5px;line-height:1.45}
.ig-warn{color:#fbbf24;font-style:normal}
.ig-field{width:100%;min-width:0;height:38px;padding:0 12px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.045);color:var(--text);font:13px/1.2 inherit;outline:none;transition:border-color .18s,background .18s}
.ig-field::placeholder{color:var(--muted)}
.ig-field:focus{border-color:color-mix(in srgb,var(--acc) 55%,transparent);background:rgba(255,255,255,.07)}
.ig-field-sm{height:32px;font-size:12px;padding:0 9px;border-radius:10px}
select.ig-field{appearance:auto;cursor:pointer}
select.ig-field option{background:#0d1226;color:#eef2ff}
input[type=date].ig-field{color-scheme:dark}
.ig-add-row{display:flex;gap:8px;align-items:center}
.ig-add-btn{display:grid;place-items:center;width:38px;height:38px;flex:none;padding:0;border:1px solid color-mix(in srgb,var(--acc) 45%,transparent);border-radius:12px;background:color-mix(in srgb,var(--acc) 24%,rgba(10,14,28,.6));color:var(--text);cursor:pointer;transition:background .18s,border-color .18s,opacity .18s}
.ig-add-btn:hover:not(:disabled){background:color-mix(in srgb,var(--acc) 40%,rgba(10,14,28,.6))}
.ig-add-btn:disabled{opacity:.4;cursor:default}
.ig-add-meta{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.ig-add-meta > select,.ig-add-meta > input{flex:1 1 110px;width:auto}
.ig-btn{display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 12px;border:1px solid color-mix(in srgb,var(--acc) 42%,transparent);border-radius:10px;background:color-mix(in srgb,var(--acc) 22%,rgba(10,14,28,.5));color:var(--text);font:600 12px/1 "Geist Variable",sans-serif;cursor:pointer;transition:background .18s,opacity .18s}
.ig-btn:hover:not(:disabled){background:color-mix(in srgb,var(--acc) 36%,rgba(10,14,28,.5))}
.ig-btn:disabled{opacity:.45;cursor:default}
.ig-btn-ghost{border-color:var(--line);background:rgba(255,255,255,.035);color:var(--sub)}
.ig-btn-ghost:hover:not(:disabled){background:rgba(255,255,255,.08)}
.ig-voice-preview{display:flex;align-items:center;gap:10px;margin:8px 0 2px;flex-wrap:wrap}
.ig-voice-preview .ig-btn{flex:none}
.ig-voice-note{font-size:11px;color:var(--muted);line-height:1.35}
.ig-voice-library{margin:10px 0 4px;padding:10px 12px;border:1px solid color-mix(in srgb,var(--sub) 18%,transparent);border-radius:10px;max-height:240px;overflow:auto}
.ig-voice-library-head{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;margin-bottom:6px;font-size:12px}
.ig-voice-pack{display:flex;align-items:flex-start;gap:8px;padding:5px 0;font-size:12px;cursor:pointer;line-height:1.35}
.ig-voice-pack input{margin-top:2px}
.ig-voice-pack-body{display:flex;flex-direction:column;gap:2px;color:var(--sub)}
.ig-voice-pack-voices{font-size:11px;color:var(--muted)}
.ig-voice-pack-state{color:var(--muted)}
.ig-mini-btn{display:inline-grid;place-items:center;width:24px;height:24px;margin-left:6px;padding:0;border:1px solid var(--line);border-radius:8px;background:rgba(255,255,255,.03);color:var(--muted);cursor:pointer}
.ig-mini-btn:hover{color:var(--text);background:rgba(255,255,255,.08)}
.ig-x{display:inline-grid;place-items:center;width:24px;height:24px;flex:none;padding:0;border:0;border-radius:8px;background:none;color:var(--muted);font-size:17px;line-height:1;cursor:pointer}
.ig-x:hover{color:#fda4af;background:color-mix(in srgb,#fb7185 14%,transparent)}
.ig-task-list,.ig-goal-list,.ig-result-list,.ig-perm-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.ig-task{display:flex;align-items:flex-start;gap:9px;padding:9px 10px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.028)}
.ig-task.is-done{opacity:.6}
.ig-check{display:grid;place-items:center;width:20px;height:20px;margin-top:1px;flex:none;padding:0;border:1.5px solid color-mix(in srgb,var(--acc2) 55%,var(--line-strong));border-radius:7px;background:transparent;color:transparent;cursor:pointer;transition:background .16s,color .16s,border-color .16s}
.ig-check:hover{background:color-mix(in srgb,var(--acc2) 22%,transparent);color:var(--acc2)}
.ig-check.is-on{border-color:var(--acc2);background:color-mix(in srgb,var(--acc2) 22%,transparent);color:var(--acc2)}
.ig-task-main{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px}
.ig-task-title{font-size:13.5px;line-height:1.35;color:var(--text);overflow-wrap:anywhere}
.ig-task-meta{display:flex;flex-wrap:wrap;gap:4px 8px;font-size:11px;color:var(--muted)}
.ig-task-meta span{white-space:nowrap}
.ig-prio{font-style:normal;font-weight:700;letter-spacing:.04em;text-transform:uppercase;font-size:10px}
.ig-prio-high{color:#fbbf24}.ig-prio-urgent{color:#fb7185}.ig-prio-low{color:var(--muted)}
.ig-details{margin-top:2px}
.ig-details summary{color:var(--muted);font-size:12px;cursor:pointer;margin-bottom:8px}
.ig-goal{display:flex;flex-direction:column;gap:6px;padding:9px 11px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.028)}
.ig-goal-top{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.ig-goal-title{font-size:13.5px;color:var(--text);flex:1;min-width:0}
.ig-goal-meta{font-size:11px;color:var(--muted);white-space:nowrap}
.ig-progress{height:4px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.ig-progress i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--acc),var(--acc2));transition:width .3s ease}
.ig-chip-row{display:flex;flex-wrap:wrap;gap:6px}
.ig-chip{display:inline-flex;align-items:center;gap:7px;padding:5px 10px;border:1px solid var(--line);border-radius:999px;background:rgba(255,255,255,.03);font-size:12px;color:var(--sub)}
.ig-chip b{font:600 10.5px/1 "Geist Variable",sans-serif;color:var(--acc2)}
.ig-status-card{display:flex;flex-direction:column;gap:9px;padding:12px 13px;border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.028)}
.ig-status-row{display:flex;justify-content:space-between;gap:12px;font-size:12.5px;color:var(--muted)}
.ig-status-row code{font:11.5px/1.4 "Cascadia Mono",Consolas,monospace;color:var(--sub);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:72%;direction:rtl;text-align:left}
.ig-indexing{display:flex;flex-direction:column;gap:5px;font-size:11.5px;color:var(--muted)}
.ig-indexing span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ig-status-actions{display:flex;gap:8px;flex-wrap:wrap}
.ig-result-list{gap:8px}
.ig-result{display:flex;flex-direction:column;gap:3px;width:100%;text-align:left;padding:10px 12px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.028);color:inherit;cursor:pointer;transition:border-color .18s,background .18s}
.ig-result:hover,.ig-result.on{border-color:color-mix(in srgb,var(--acc) 48%,transparent);background:color-mix(in srgb,var(--acc) 10%,rgba(255,255,255,.028))}
.ig-result-title{font:600 13px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.ig-result-path{font:11px/1.3 "Cascadia Mono",Consolas,monospace;color:color-mix(in srgb,var(--acc2) 75%,var(--muted));overflow-wrap:anywhere}
.ig-result-snip{font-size:12.5px;line-height:1.5;color:var(--sub);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.ig-preview{margin-top:4px;border:1px solid var(--line-strong);border-radius:14px;background:rgba(5,8,18,.72);overflow:hidden}
.ig-preview-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;padding:10px 12px;border-bottom:1px solid var(--line)}
.ig-preview-head div{display:flex;flex-direction:column;gap:2px;min-width:0}
.ig-preview-head b{font:600 12.5px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.ig-preview-head span{font:11px/1.3 "Cascadia Mono",Consolas,monospace;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ig-preview pre{margin:0;padding:12px;max-height:260px;overflow:auto;font:11.5px/1.55 "Cascadia Mono",Consolas,monospace;color:var(--sub);white-space:pre-wrap;overflow-wrap:anywhere;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.ig-inline-label{display:inline-flex;align-items:center;gap:8px;font-size:12px;color:var(--muted)}
.ig-inline-label .ig-field-sm{width:auto}
.ig-perm-list{gap:5px}
.ig-perm-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.024)}
.ig-perm-name{display:flex;flex-direction:column;gap:1px;min-width:0}
.ig-perm-name b{font:600 12.5px/1.3 "Geist Variable",sans-serif;color:var(--text);text-transform:capitalize}
.ig-perm-name span{font-size:11px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:230px}
.ig-seg{display:inline-flex;flex:none;padding:2px;border:1px solid var(--line);border-radius:10px;background:rgba(5,8,18,.55);gap:2px}
.ig-seg button{height:24px;padding:0 8px;border:0;border-radius:8px;background:transparent;color:var(--muted);font:600 10.5px/1 "Geist Variable",sans-serif;letter-spacing:.02em;cursor:pointer;transition:background .16s,color .16s}
.ig-seg button:hover:not(:disabled){color:var(--text);background:rgba(255,255,255,.06)}
.ig-seg button.on{color:#fff}
.ig-seg button.on-allow{background:color-mix(in srgb,#5eead4 28%,#10162e);color:#ccfbf1}
.ig-seg button.on-ask{background:color-mix(in srgb,#a78bfa 34%,#10162e);color:#ede9fe}
.ig-seg button.on-deny{background:color-mix(in srgb,#fb7185 34%,#10162e);color:#ffe4e6}
.ig-brief{border:1px solid color-mix(in srgb,var(--acc2) 38%,transparent);border-radius:14px;background:color-mix(in srgb,var(--acc2) 8%,rgba(5,8,18,.72));overflow:hidden}
.ig-brief .ig-preview-head{border-bottom:1px solid var(--line)}
.ig-brief p{margin:0;padding:10px 12px;font-size:12.5px;line-height:1.55;color:var(--sub)}
.ig-notice{margin:0;padding:8px 11px;border:1px solid color-mix(in srgb,var(--acc2) 32%,transparent);border-radius:12px;background:color-mix(in srgb,var(--acc2) 8%,transparent);color:var(--sub);font-size:12px;line-height:1.45;overflow-wrap:anywhere}
.ig-rule-list{display:flex;flex-direction:column;gap:7px;list-style:none;margin:0;padding:0}
.ig-rule{display:flex;flex-direction:column;gap:6px;padding:9px 11px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.028)}
.ig-rule.is-paused{opacity:.62}
.ig-rule-top{display:flex;align-items:center;gap:8px}
.ig-rule-toggle{display:inline-flex;align-items:center;flex:none;margin:0}
.ig-rule-toggle input{width:16px;height:16px;accent-color:var(--acc2);cursor:pointer}
.ig-rule-main{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.ig-rule-name{display:inline-flex;align-items:center;gap:5px;font:600 13px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.ig-rule-when{font-size:11.5px;color:var(--muted);overflow-wrap:anywhere}
.ig-rule-meta{display:flex;flex-wrap:wrap;gap:4px 10px;padding-left:24px;font-size:11px;color:var(--muted)}
.ig-rule-result{margin:0;padding-left:24px;font-size:11.5px;line-height:1.45;color:var(--sub);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.ig-rule-result.is-error{color:#fda4af}
.ig-form{display:flex;flex-direction:column;gap:8px;padding:11px 12px;border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.028)}
.ig-form-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.ig-form-row > .ig-field{flex:1 1 120px;min-width:0}
.ig-form .ig-field{height:34px;font-size:12.5px;border-radius:10px;padding:0 9px}
.ig-form input[type=time]{color-scheme:dark}
.ig-form-actions{display:flex;justify-content:flex-end}
.ig-form-row .ig-unit{font-size:11.5px;color:var(--muted);flex:none}
.ig-run-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px;font-size:11.5px}
.ig-run-list li{display:flex;flex-direction:column;gap:1px;padding:6px 9px;border-left:2px solid var(--line);border-radius:0 8px 8px 0;background:rgba(255,255,255,.02)}
.ig-run-list b{font-weight:600;color:var(--text)}
.ig-run-list span{font-size:10.5px;color:var(--muted)}
.ig-run-list em{font-style:normal;color:var(--sub);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ig-run-list em.is-error{color:#fda4af}
.ig-job-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.ig-job{display:flex;flex-direction:column;gap:4px;padding:8px 11px;border:1px solid var(--line);border-radius:13px;background:rgba(255,255,255,.028)}
.ig-job-top{display:flex;align-items:center;gap:8px}
.ig-job-topic{flex:1;min-width:0;font:600 12.5px/1.35 "Geist Variable",sans-serif;color:var(--text);overflow-wrap:anywhere}
.ig-job-status{padding:2px 7px;border-radius:999px;font:600 9.5px/1.5 "Geist Variable",sans-serif;letter-spacing:.06em;text-transform:uppercase;flex:none;border:1px solid var(--line)}
.ig-job-status.is-running{color:var(--acc2);border-color:color-mix(in srgb,var(--acc2) 45%,transparent);background:color-mix(in srgb,var(--acc2) 10%,transparent)}
.ig-job-status.is-done{color:#86efac;border-color:color-mix(in srgb,#34d399 40%,transparent);background:color-mix(in srgb,#34d399 9%,transparent)}
.ig-job-status.is-failed{color:#fda4af;border-color:color-mix(in srgb,#fb7185 40%,transparent);background:color-mix(in srgb,#fb7185 9%,transparent)}
.ig-job-meta{font-size:11px;color:var(--muted);overflow-wrap:anywhere}
.ig-job-err{font-size:11.5px;color:#fda4af;overflow-wrap:anywhere}
.ig-art-view{border:1px solid var(--line-strong);border-radius:14px;background:rgba(5,8,18,.5);padding:11px 12px}
.ig-art-head{display:flex;flex-direction:column;gap:2px;margin-bottom:6px}
.ig-art-head b{font:600 14px/1.3 "Geist Variable",sans-serif;color:var(--text)}
.ig-art-head span{font-size:11px;color:var(--muted)}
.ig-art-actions{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:10px}
.ig-art-actions .ig-btn{height:29px;padding:0 9px;font-size:11.5px;border-radius:9px}
.ig-art-actions .ig-x{margin-left:0}
.ig-md{font-size:12.5px;line-height:1.55;color:var(--sub);padding:2px 2px 4px}
.ig-md h1{font:600 17px/1.25 "Geist Variable",sans-serif;color:var(--text);margin:4px 0 8px;letter-spacing:-.01em}
.ig-md h2{font:600 11px/1.3 "Geist Variable",sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:16px 0 6px}
.ig-md h3{font:600 12.5px/1.35 "Geist Variable",sans-serif;color:var(--text);margin:12px 0 4px}
.ig-md p{margin:0 0 8px}
.ig-md ul,.ig-md ol{margin:0 0 8px;padding-left:18px}
.ig-md li{margin:2px 0}
.ig-md strong{color:var(--text);font-weight:600}
.ig-md a{color:var(--acc2);text-decoration:none;overflow-wrap:anywhere}
.ig-md a:hover{text-decoration:underline}
.ig-md code{font:11px/1.4 "Cascadia Mono",Consolas,monospace;background:rgba(255,255,255,.07);padding:1px 4px;border-radius:5px;color:var(--text)}
.ig-md pre{margin:8px 0;padding:9px 10px;border:1px solid var(--line);border-radius:10px;background:rgba(5,8,18,.6);overflow-x:auto}
.ig-md pre code{background:none;padding:0}
.ig-md table{width:100%;border-collapse:collapse;margin:8px 0;font-size:11.5px}
.ig-md th,.ig-md td{border:1px solid var(--line);padding:5px 7px;text-align:left;vertical-align:top}
.ig-md th{background:rgba(255,255,255,.045);color:var(--text);font-weight:600}
.ig-md blockquote{margin:8px 0;padding-left:10px;border-left:2px solid var(--acc);color:var(--muted)}
.ig-md hr{border:0;border-top:1px solid var(--line);margin:12px 0}
.ig-conn-card{display:flex;flex-direction:column;gap:9px;padding:12px;border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.028)}
.ig-conn-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.ig-conn-title{font:600 13.5px/1.2 "Geist Variable",sans-serif;color:var(--text)}
.ig-conn-sub{font-size:11.5px;color:var(--muted);line-height:1.45;overflow-wrap:anywhere}
.ig-conn-sub code{font:10.5px/1.4 "Cascadia Mono",Consolas,monospace;color:var(--sub);overflow-wrap:anywhere}
.ig-badges{display:flex;flex-wrap:wrap;gap:5px}
.ig-badge{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border:1px solid var(--line);border-radius:999px;font:600 9.5px/1.4 "Geist Variable",sans-serif;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);background:rgba(255,255,255,.02)}
.ig-badge i{width:5px;height:5px;border-radius:50%;background:var(--muted)}
.ig-badge.on{color:#99f6e4;border-color:color-mix(in srgb,#5eead4 40%,transparent);background:color-mix(in srgb,#5eead4 8%,transparent)}
.ig-badge.on i{background:#5eead4;box-shadow:0 0 6px #5eead4}
.ig-mcp-tools{display:flex;flex-wrap:wrap;gap:5px}
.ig-mcp-tools code{font:10.5px/1.4 "Cascadia Mono",Consolas,monospace;padding:2px 6px;border-radius:6px;background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--sub)}
.ig-rule-name .ig-job-status{margin-left:4px}
.ig-diff{margin:0;padding:10px;border:1px solid var(--line);border-radius:10px;background:rgba(5,8,18,.6);font:11px/1.5 "Cascadia Mono",Consolas,monospace;white-space:pre-wrap;max-height:260px;overflow:auto;color:var(--sub)}
@media (max-width:720px){
  .ig-tabs{padding:8px 10px 0}
  .ig-tab{font-size:11px}
  .ig-perm-row{flex-direction:column;align-items:stretch}
  .ig-seg{justify-content:space-between}
  .ig-perm-name span{max-width:none}
}

/* ============ tour + voice enrolment (IgrisTour component) ============ */
.jv-panel{position:relative;display:flex;flex-direction:column;min-height:0;padding:14px 16px;border:1px solid var(--line);border-radius:18px;background:linear-gradient(180deg,rgba(255,255,255,.055),rgba(255,255,255,.022)),var(--panel);backdrop-filter:blur(22px) saturate(1.25);box-shadow:0 24px 60px -34px rgba(0,0,0,.85),inset 0 1px 0 rgba(255,255,255,.06)}
.jv-tour-scrim{justify-content:center;align-items:center;z-index:90;background:rgba(2,4,12,.66)}
.jv-tour{width:min(560px,calc(100% - 32px));max-height:calc(100% - 48px);overflow-y:auto;gap:12px;padding:24px 28px;font-size:14.5px;line-height:1.55;color:var(--sub);border-radius:22px}
.jv-tour h2{margin:0;font:600 18px/1.2 "Geist Variable",sans-serif;letter-spacing:-.015em;color:var(--text);text-transform:none}
.jv-tour p,.jv-tour ul{margin:0;color:var(--muted)}
.jv-tour ul{padding-left:20px;display:flex;flex-direction:column;gap:6px}
.jv-tour b{color:var(--text)}
.jv-tour kbd{padding:2px 6px;border:1px solid var(--line-strong);border-radius:6px;font:12px "Cascadia Mono",Consolas,monospace;background:rgba(255,255,255,.05)}
.jv-tour-dots{display:flex;gap:6px}
.jv-tour-dots span{width:24px;height:4px;border-radius:99px;background:rgba(255,255,255,.1)}
.jv-tour-dots .done{background:color-mix(in srgb,var(--acc) 45%,transparent)}
.jv-tour-dots .on{background:linear-gradient(90deg,var(--acc),var(--acc2))}
.jv-tour-count{color:var(--muted);font-size:12px;letter-spacing:.04em}
.jv-tour-foot{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px;position:sticky;bottom:0;flex-shrink:0;padding:10px 0;background:var(--panel);z-index:1}
.jv-tour-foot span{flex:1}
.jv-tour .jv-reset{padding:0 18px}
.jv-skills{margin:0;display:flex;flex-direction:column;gap:8px}
.jv-skills div{display:grid;grid-template-columns:130px 1fr;gap:12px}
.jv-skills dt{color:var(--acc2);font:600 11px/1.6 "Geist Variable",sans-serif;letter-spacing:.06em;text-transform:uppercase}
.jv-skills dd{margin:0;color:var(--muted);font-size:13.5px;line-height:1.45}
.jv-skills small{display:block;color:var(--text);font-size:13px}
.jv-voice{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.jv-voice li{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:rgba(255,255,255,.025)}
.jv-voice li.next{border-color:color-mix(in srgb,var(--acc) 55%,transparent)}
.jv-voice li.rec{border-color:var(--acc);box-shadow:0 0 0 3px color-mix(in srgb,var(--acc) 16%,transparent)}
.jv-voice li.ok .jv-icon{color:#34d399}
.jv-voice-line{flex:1;min-width:0;color:var(--text)}
.jv-voice-rec{width:100%;color:var(--acc2);animation:jv-blink 1s infinite}
.jv-voice-actions{display:flex;gap:10px}
.jv-voice-status{min-height:1.5em;color:var(--text)!important}

/* ============ splash ============ */
.jv-splash{position:fixed;inset:0;z-index:100;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;background:radial-gradient(700px 500px at 50% 42%,color-mix(in srgb,var(--acc) 20%,#0a0f1e),#05070f 72%);pointer-events:none;animation:jv-splash 2.1s ease forwards}
.ig-splash-orb{width:78px;height:78px;border-radius:22px;margin-bottom:8px;object-fit:cover;box-shadow:0 0 60px -6px color-mix(in srgb,var(--acc) 70%,transparent),0 0 100px -20px color-mix(in srgb,var(--acc2) 60%,transparent);animation:ig-breathe 2.4s ease-in-out infinite}
.jv-splash .jv-brand{font-size:48px;letter-spacing:-.02em}
.jv-splash .jv-sub{margin-top:4px;font:500 11.5px/1.3 "Geist Variable",sans-serif;letter-spacing:.02em;color:var(--muted)}
.jv-splash .jv-url{color:var(--muted);opacity:.85}
@keyframes jv-splash{0%,70%{opacity:1}100%{opacity:0;visibility:hidden}}

/* ============ vision mode + humanoid ============ */
.jv-captions{position:fixed;left:50%;bottom:96px;transform:translateX(-50%);z-index:85;width:min(760px,86vw);display:flex;flex-direction:column;gap:6px;align-items:center;pointer-events:none;text-align:center;transition:opacity .35s ease,transform .35s ease,visibility 0s linear 0s}
.jv-captions.is-hidden{opacity:0;visibility:hidden;transform:translateX(-50%) translateY(8px);transition:opacity .3s ease,transform .3s ease,visibility 0s linear .3s}
.jv-cap{margin:0;padding:8px 14px;border-radius:14px;background:rgba(8,12,24,.68);backdrop-filter:blur(12px);color:#fff;font-size:17px;line-height:1.4;max-height:5.6em;overflow:hidden;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical}
.jv-cap-user{font-size:14px;color:rgba(255,255,255,.78)}
.jv-humanoid{position:fixed;inset:0;z-index:0;pointer-events:none}
.jv-humanoid iframe{width:100%;height:100%;border:0;display:block}
.jv-look-humanoid{background:#03050c}
.jv-look-humanoid .ig-ambient,.jv-look-humanoid .ig-orb-wrap{display:none}
.jv-look-humanoid .ig-stage{justify-content:flex-end;padding-bottom:188px}
.jv-look-humanoid .ig-under{flex-direction:row;align-items:center;padding:9px 16px;border:1px solid rgba(255,255,255,.14);border-radius:999px;background:rgba(8,12,24,.52);backdrop-filter:blur(14px)}
.jv-look-humanoid .ig-under .jv-live{display:none}
.jv-look-humanoid .jv-brand-row,.jv-look-humanoid .ig-top-actions{z-index:40}
.jv-look-humanoid .ig-edge{opacity:.45}
.jv-vision-full{background:transparent}
.jv-vision-full .ig-ambient,.jv-vision-full .jv-humanoid,.jv-vision-full .ig-orb-wrap,.jv-vision-full .ig-under,.jv-vision-full .ig-composer,.jv-vision-full .ig-composer-toggle,.jv-vision-full .ig-captions,.jv-vision-full .ig-edge{display:none!important}
.jv-vision-full .ig-stage,.jv-vision-full .jv-splash{display:none}
.jv-vision-full .ig-brand-row,.jv-vision-full .ig-top-actions{z-index:90}
.jv-vision-mini>:not(.jv-vis){display:none!important}

/* ============ motion ============ */
@keyframes ig-spin{to{transform:rotate(360deg)}}
@keyframes ig-breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.035)}}
@keyframes jv-blink{50%{opacity:.35}}
@keyframes jv-fade{from{opacity:0}}
@keyframes jv-slide{from{transform:translateX(30px);opacity:0}}
@keyframes jv-fade-up{from{opacity:0;transform:translateY(-2px)}to{opacity:1;transform:none}}

/* ============ responsive ============ */
@media (max-height:760px) and (min-width:721px){
  .jv{--orb:min(50vh,42vw,480px)}
  .ig-stage{padding-top:64px;padding-bottom:150px}
  .ig-captions{bottom:88px}
  .ig-cap{font-size:15px}
}
@media (max-width:1023px){
  .ig-edge{display:none}
  .ig-composer{width:min(620px,calc(100% - 28px))}
}
@media (max-width:720px){
  .jv{--orb:min(50vh,66vw,320px);--orbit-r:calc(var(--orb) / 2 + 38px)}
  .ig-brand-row{top:14px;left:14px;gap:4px}
  .ig-wordmark{font-size:17px}
  .ig-brand-sub,.ig-brand-credit{display:none}
  .jv-brand{font-size:22px}
  .jv-splash .jv-brand{font-size:38px}
  .ig-top-actions{top:14px;right:14px;gap:6px}
  .jv-clock{display:none}
  .jv-icon{width:34px;height:34px}
  .ig-stage{padding:64px 14px 152px;gap:8px}
  .ig-under{min-height:48px;gap:4px}
  .jv-status{font-size:12.5px}
  .jv-live{font-size:12px}
  .ig-mode-pill{padding:5px 9px;font-size:8.5px}
  .ig-orbit-chip{font-size:11px;padding:6px 10px;gap:5px}
  .ig-composer{bottom:12px;width:calc(100% - 24px);padding:6px 8px;border-radius:22px}
  .ig-composer input{height:40px;font-size:15px}
  .ig-composer-mic,.ig-send{width:36px;height:36px}
  .ig-composer-close{width:30px;height:30px}
  .ig-composer-toggle{bottom:12px;height:38px;padding:0 13px;font-size:10px}
  .ig-under-mic{padding:5px 9px;font-size:8.5px}
  .ig-captions{bottom:76px;width:calc(100% - 28px);gap:4px}
  .ig-cap{font-size:14px;padding:6px 12px}
  .ig-cap-user{font-size:11.5px}
  .ig-sheet{top:8px;bottom:8px;left:8px;right:8px;width:auto;border-radius:22px}
  .ig-sheet-left,.ig-sheet-right{width:auto}
  .jv-look-humanoid .ig-stage{padding-bottom:150px}
  .jv-look-humanoid .ig-under{padding:7px 12px}
  .jv-captions{bottom:72px}
  .jv-cap{font-size:14px}
}
.ig-closed{position:fixed;inset:0;z-index:200;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:32px;text-align:center;background:radial-gradient(circle at 50% 40%,#131b3a,#04060f 70%);color:var(--sub)}
.ig-closed-mark{font:800 28px/1 "Unbounded Variable","Geist Variable",sans-serif;letter-spacing:.15em;color:var(--text)}
.ig-closed h2{margin:0;font:600 20px/1.2 "Geist Variable",sans-serif;color:var(--text)}
.ig-closed p{margin:0;max-width:420px;font-size:13px;color:var(--muted)}
.ig-closed-actions{display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-top:6px}
@media (prefers-reduced-motion:reduce){
  .ig-aurora,.ig-stars,.ig-core-halo,.ig-core-ring,.ig-splash-orb,.jv-dots,.jv-dot,.jv-pulse,.ig-orbit-track,.ig-orbit-chip,.ig-orbit-chip.is-running i{animation:none!important}
  .ig-orbit-chip, .ig-orbit-chip.is-running{animation:none!important}
  .jv-splash{display:none}
  .jv-scrim,.jv-drawer,.ig-sheet,.ig-captions,.ig-cap{animation:none!important}
}
`;
