import { describe, expect, it } from 'vitest';
import { bands, pointsError } from './policy';

const now = { signal: 51, auth: 71, block: 81 };

describe('점수 기준', () => {
  it('순서가 맞고 현재와 다른 정수만 저장할 수 있다', () => {
    expect(pointsError({ signal: 50, auth: 70, block: 80 }, now)).toBe('');
    expect(pointsError(now, now)).toContain('같습니다');
    expect(pointsError({ ...now, auth: 81 }, now)).toContain('순서');
    expect(pointsError({ ...now, block: 101 }, now)).toContain('1~100');
    expect(pointsError({ ...now, signal: NaN }, now)).toContain('1~100');
  });

  it('구간이 0~100을 빈틈없이 나눈다', () => {
    expect(bands(now).map((b) => b[0])).toEqual(['0~50', '51~70', '71~80', '81~100']);
    expect(bands({ signal: 98, auth: 99, block: 100 }).map((b) => b[0])).toEqual(['0~97', '98', '99', '100']);
  });
});
