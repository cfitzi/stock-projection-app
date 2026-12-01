import { useEffect, useRef, useState } from "react";

/** The value as it was once it stopped changing for `delayMs`. */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSettled(value);
    }, delayMs);
    return () => {
      window.clearTimeout(timer);
    };
  }, [value, delayMs]);
  return settled;
}

/**
 * A function that calls `callback` only once calls to it stopped for `delayMs`,
 * with the last arguments. The latest `callback` is used, so it may close over
 * fresh state.
 */
export function useDebouncedCallback<A extends unknown[]>(
  callback: (...args: A) => void,
  delayMs: number,
): (...args: A) => void {
  const latest = useRef(callback);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => {
    latest.current = callback;
  });
  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
    },
    [],
  );
  return (...args: A): void => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      latest.current(...args);
    }, delayMs);
  };
}
