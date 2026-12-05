import { describe, it, expect } from 'vitest';
import { inRange } from '../validator.js';

describe('inRange', () => {
  it('checks bounds', () => {
    expect(inRange(5, 1, 10)).toBe(true);
    expect(inRange(0, 1, 10)).toBe(false);
  });
});
