import { describe, expect, it } from 'vitest';
import { talonCommand } from './talonCommand';

describe('talonCommand', () => {
  it.each([
    'talon mode',
    'Talon mode.',
    'turn on talon mode',
    'please open talon mode',
    'enable talon mode',
    'activate talon mode',
    'Igris, talon mode',
    'hey igris, talon mode please',
    'pilot mode',
  ])('recognises on: %s', (text) => {
    expect(talonCommand(text)).toBe('on');
  });

  it.each([
    'stop talon',
    'stop talon mode',
    'exit talon mode',
    'turn off talon',
    'turn off talon mode',
    'turn talon off',
    'turn talon mode off',
    'talon mode off',
    'talon mode off please',
    'talon off',
    'disable talon',
    'Igris, turn talon off',
    'stop pilot',
  ])('recognises off: %s', (text) => {
    expect(talonCommand(text)).toBe('off');
  });

  it.each([
    'what is talon mode',
    'talon',
    'open calculator',
    'show me talon mode settings',
    '',
    '   ',
  ])('ignores ordinary speech: %s', (text) => {
    expect(talonCommand(text)).toBeNull();
  });
});
