const OUR_NAME = "localhost"; // put your own domain here when you put the app online

/**
 * Any website can point its own name at this machine (DNS rebinding). Its pages could then use the app like our own.
 * Not even 127.0.0.1 is ours: Juice Shop is opened under that name, and would be handed our login cookie.
 */
export const isOurs = (host: string | null) => host?.split(":")[0] === OUR_NAME;

/** The same page under our own name */
export function underOurName(page: URL, host: string | null) {
  const url = new URL(page);
  url.hostname = OUR_NAME;
  url.port = host?.match(/:(\d+)$/)?.[1] ?? "";
  return url;
}
