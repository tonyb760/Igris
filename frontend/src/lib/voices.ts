/** Voice language helpers shared by the HUD voice settings and preview. */

export type VoiceLang =
  | 'en-IN'
  | 'en-GB'
  | 'en-US'
  | 'hi-IN'
  | 'fr-FR'
  | 'es-ES'
  | 'it-IT'
  | 'de-DE';

export const LANGUAGE_OPTIONS: Array<{ value: VoiceLang; label: string }> = [
  { value: 'en-IN', label: 'English (India)' },
  { value: 'en-GB', label: 'English (UK)' },
  { value: 'en-US', label: 'English (US)' },
  { value: 'hi-IN', label: 'Hindi (Igris replies in Hindi)' },
  { value: 'fr-FR', label: 'French (Français)' },
  { value: 'es-ES', label: 'Spanish (Español)' },
  { value: 'it-IT', label: 'Italian (Italiano)' },
  { value: 'de-DE', label: 'German (Deutsch)' },
];

export function normalizeVoiceLang(value: unknown, fallback: VoiceLang = 'en-IN'): VoiceLang {
  return LANGUAGE_OPTIONS.some((o) => o.value === value) ? (value as VoiceLang) : fallback;
}

export function primaryLang(lang: string): string {
  return String(lang || 'en').slice(0, 2).toLowerCase();
}

/** Language a voice naturally speaks, derived from its ID/prefix. */
export function languageForVoice(voiceId: string): VoiceLang {
  const edge = /^(en-US|en-GB|en-IN|fr-FR|es-ES|it-IT|de-DE)-/.exec(voiceId || '');
  if (edge) return edge[1] as VoiceLang;
  // Kokoro IDs are `{lang}{gender}_{name}` (af_heart, bm_george, ff_siwis...).
  const first = String(voiceId || '').slice(0, 1).toLowerCase();
  const kokoro: Record<string, VoiceLang> = {
    a: 'en-US',
    b: 'en-GB',
    h: 'hi-IN',
    f: 'fr-FR',
    e: 'es-ES',
    i: 'it-IT',
  };
  return kokoro[first] ?? 'en-US';
}

export const PREVIEW_SAMPLES: Record<VoiceLang, string> = {
  'en-IN': 'Good evening, sir. This is how I sound.',
  'en-GB': 'Good evening, sir. This is how I sound.',
  'en-US': 'Good evening, sir. This is how I sound.',
  'hi-IN': 'नमस्ते सर। यह मेरी आवाज़ का एक छोटा नमूना है।',
  'fr-FR': 'Bonsoir, monsieur. Voici ma voix.',
  'es-ES': 'Buenas noches, señor. Así sueno.',
  'it-IT': 'Buonasera, signore. Questa è la mia voce.',
  'de-DE': 'Guten Abend. So klinge ich.',
};

/** Preview sample in the selected voice's own language. */
export function previewSample(engine: string, voiceId: string, lang: string): string {
  const code = normalizeVoiceLang(lang);
  const sampleLang = engine === 'browser' ? code : languageForVoice(voiceId);
  return PREVIEW_SAMPLES[sampleLang] ?? PREVIEW_SAMPLES['en-US'];
}

/** Browser/Edge Web Speech voices that match the selected language. */
export function browserVoiceMatches(voiceLang: string, uiLang: string): boolean {
  return String(voiceLang || '').toLowerCase().startsWith(primaryLang(uiLang));
}

export function languageInstruction(lang: string): string {
  const code = primaryLang(lang);
  if (code === 'hi') {
    return 'Reply in simple spoken Hindi written in Devanagari script (keep English tech words in Latin letters).';
  }
  if (code === 'fr') {
    return (
      'Reply in French (Français). If the user speaks English, still reply in French ' +
      'unless they ask for another language.'
    );
  }
  if (code === 'es') {
    return (
      'Reply in Spanish (Español). If the user speaks English, still reply in Spanish ' +
      'unless they ask for another language.'
    );
  }
  if (code === 'it') {
    return (
      'Reply in Italian (Italiano). If the user speaks English, still reply in Italian ' +
      'unless they ask for another language.'
    );
  }
  if (code === 'de') {
    return (
      'Reply in German (Deutsch). If the user speaks English, still reply in German ' +
      'unless they ask for another language.'
    );
  }
  return (
    'Reply in English. If the user speaks Hindi or Hinglish, reply in simple Hindi written in Devanagari script ' +
    '(keep English tech words in Latin letters). Never write Hindi words in Latin letters: the voice cannot say them.'
  );
}
