import { describe, expect, it } from 'vitest';
import {
  PREVIEW_SAMPLES,
  browserVoiceMatches,
  languageForVoice,
  languageInstruction,
  normalizeVoiceLang,
  previewSample,
} from './voices';

describe('voice language helpers', () => {
  it('maps Edge and Kokoro voice IDs to their language', () => {
    expect(languageForVoice('fr-FR-YvesNeural')).toBe('fr-FR');
    expect(languageForVoice('de-DE-TanjaNeural')).toBe('de-DE');
    expect(languageForVoice('es-ES-AlvaroNeural')).toBe('es-ES');
    expect(languageForVoice('it-IT-DiegoNeural')).toBe('it-IT');
    expect(languageForVoice('en-GB-OliverNeural')).toBe('en-GB');
    expect(languageForVoice('af_heart')).toBe('en-US');
    expect(languageForVoice('bf_emma')).toBe('en-GB');
    expect(languageForVoice('ff_siwis')).toBe('fr-FR');
    expect(languageForVoice('em_alex')).toBe('es-ES');
    expect(languageForVoice('im_nicola')).toBe('it-IT');
    expect(languageForVoice('hm_omega')).toBe('hi-IN');
  });

  it('previews a sample in the selected voice language', () => {
    expect(previewSample('igris', 'fr-FR-YvesNeural', 'en-IN')).toBe(PREVIEW_SAMPLES['fr-FR']);
    expect(previewSample('kokoro', 'ff_siwis', 'en-IN')).toBe(PREVIEW_SAMPLES['fr-FR']);
    expect(previewSample('igris', 'de-DE-ChristophNeural', 'en-US')).toBe(PREVIEW_SAMPLES['de-DE']);
    expect(previewSample('kokoro', 'hf_alpha', 'en-IN')).toBe(PREVIEW_SAMPLES['hi-IN']);
    expect(previewSample('browser', '', 'es-ES')).toBe(PREVIEW_SAMPLES['es-ES']);
  });

  it('normalizes unknown languages to English', () => {
    expect(normalizeVoiceLang('fr-FR')).toBe('fr-FR');
    expect(normalizeVoiceLang('nope')).toBe('en-IN');
    expect(normalizeVoiceLang(undefined)).toBe('en-IN');
  });

  it('matches browser voices by primary language', () => {
    expect(browserVoiceMatches('fr-FR', 'fr-FR')).toBe(true);
    expect(browserVoiceMatches('fr_CA', 'fr-FR')).toBe(true);
    expect(browserVoiceMatches('en-GB', 'fr-FR')).toBe(false);
  });

  it('builds language instructions for every supported language', () => {
    expect(languageInstruction('fr-FR')).toContain('French');
    expect(languageInstruction('es-ES')).toContain('Spanish');
    expect(languageInstruction('it-IT')).toContain('Italian');
    expect(languageInstruction('de-DE')).toContain('German');
    expect(languageInstruction('hi-IN')).toContain('Hindi');
    expect(languageInstruction('en-IN')).toContain('English');
  });
});
