/**
 * Shows invisible characters as their code. Some of them turn text around, so it would read differently than it is, and
 * some carry a hidden message. The third accent on a letter is one too many: a pile of them paints over other lines.
 */
export const reveal = (text: string) =>
  text.replace(/[^\P{C}\n\t]|[\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}\u2800]|(?<=\p{M}{2})\p{M}/gu, code);

/**
 * For what is about to be sent: anything that isn't on a plain keyboard, so no lookalike letters either. A long gap only
 * shows how long it is, because it could push the part that matters out of sight.
 */
export const revealAll = (text: string) => text.replace(/[^\x20-\x7e\n]/gu, code).replace(/[ \n]{4,}/g, gap);

const code = (character: string) => `\\u{${character.codePointAt(0)!.toString(16)}}`;
const gap = (blank: string) =>
  /(\n *){4}| {20}/.test(blank) ? `[${blank.length} spaces and line breaks]` : blank;
