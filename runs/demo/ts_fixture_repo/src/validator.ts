export function inRange(value: number, min: number, max: number): boolean {
  if (min > max) {
    throw new Error('min must be <= max');
  }
  return value >= min && value <= max;
}
