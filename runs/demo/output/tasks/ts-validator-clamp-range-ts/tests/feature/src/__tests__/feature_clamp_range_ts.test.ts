import { describe, it, expect } from 'vitest';
import { clampNumber } from '../validator.js';

describe('clampNumber', () => {
  it('clamps below, inside, and above bounds', () => {
    expect(clampNumber(-5, 0, 10)).toBe(0);
    expect(clampNumber(5, 0, 10)).toBe(5);
    expect(clampNumber(25, 0, 10)).toBe(10);
    expect(clampNumber(3, 3, 3)).toBe(3);
  });
  it('throws Error when min > max', () => {
    expect(() => clampNumber(5, 10, 1)).toThrow(Error);
  });
});
