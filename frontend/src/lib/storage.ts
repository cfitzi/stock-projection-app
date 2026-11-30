// Small per-browser conveniences, such as a dismissed hint. Storage can be
// blocked or empty, so the app must work the same without it.

/** Tells whether a flag was remembered in this browser. */
export function readFlag(name: string): boolean {
  try {
    return window.localStorage.getItem(name) === "1";
  } catch {
    return false;
  }
}

/** Remembers a flag in this browser, if the browser allows it. */
export function writeFlag(name: string): void {
  try {
    window.localStorage.setItem(name, "1");
  } catch {
    // Nothing to do: the flag simply lasts for this visit only.
  }
}
