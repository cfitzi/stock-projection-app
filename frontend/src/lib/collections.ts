/** Tells whether two lists hold the same names, in any order. */
export function sameMembers(left: readonly string[], right: readonly string[]): boolean {
  const members = new Set(left);
  return members.size === new Set(right).size && right.every((name) => members.has(name));
}

/** The list with `name` taken out when it is in, or added when it is not. */
export function toggled(names: readonly string[], name: string): string[] {
  return names.includes(name) ? names.filter((other) => other !== name) : [...names, name];
}
