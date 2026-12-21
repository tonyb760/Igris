/**
 * Voice/text commands that turn Igris's Talon desktop mode on or off.
 * Mirrors the server-side instant commands so the HUD works even when a
 * local model bypasses /v1/igris/reply/stream.
 */
export type TalonCommand = 'on' | 'off';

const HEAD = /^(?:hey\s+|ok(?:ay)?\s+)?(?:igris\W+)?(?:please\s+|can you\s+|could you\s+)?/i;
const TAIL = /\W*(?:please|igris|sir)?\W*$/i;
const ON =
  /^(?:(?:open|start|turn on|switch to|go to|enter|enable|activate)\s+)?(?:the\s+)?(?:talon|pilot)\s+mode(?:\s+on)?$/i;
const OFF =
  /^(?:(?:exit|close|stop|end|leave|quit|disable|deactivate|cancel)\s+(?:the\s+)?(?:talon|pilot)(?:\s+mode)?|(?:turn|switch|shut)\s+off\s+(?:the\s+)?(?:talon|pilot)(?:\s+mode)?|(?:turn|switch|shut)\s+(?:the\s+)?(?:talon|pilot)(?:\s+mode)?\s+off|(?:talon|pilot)(?:\s+mode)?\s+off)$/i;

export function talonCommand(text: string): TalonCommand | null {
  const said = text
    .trim()
    .replace(HEAD, '')
    .replace(TAIL, '')
    .trim();
  if (!said) return null;
  if (OFF.test(said)) return 'off';
  if (ON.test(said)) return 'on';
  return null;
}
