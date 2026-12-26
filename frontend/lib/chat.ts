export type Message = { who: "you" | "helper"; text: string };

/**
 * The end of the chat, as much as fits into one request. The server doesn't keep the chat, so the browser sends it along
 * with each question. The proxy takes 10,000 bytes (see route.ts), and the backend 40 messages of 4,000 characters.
 */
export function newest(chat: Message[]): Message[] {
  const sent: Message[] = [];
  let bytes = 0;
  for (const { who, text } of chat.slice(-40).reverse()) {
    const message = { who, text: [...text].slice(0, 4000).join("") }; // whole characters, not halves
    bytes += new TextEncoder().encode(JSON.stringify(message)).length + 1;
    if (sent.length && bytes > 9_000) break;
    sent.unshift(message);
  }
  return sent;
}
