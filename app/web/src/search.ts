/** True if every word of the query appears somewhere in the title, in any order and case. */
export function matchesSearch(title: string, query: string): boolean {
  const haystack = title.toLowerCase();
  return query
    .toLowerCase()
    .split(/\s+/)
    .every(word => haystack.includes(word));
}
