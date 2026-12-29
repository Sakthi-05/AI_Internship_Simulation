export function overlaps(start, end, otherStart, otherEnd) {
  return start < otherEnd && end > otherStart;
}
