import { expect, it } from 'vitest';
import { score } from './format';
import { canRejudge, reviewReason } from '../features/transactions/review';
import { registrationText } from '../features/retraining/CandidateRegistration';

it('점수는 반올림하지 않아 80.9가 81로 보이지 않는다', () => {
  expect([80.9, 81, 0.99, null].map(score)).toEqual(['80', '81', '0', '점수 없음']);
});

it('일시적으로 점수를 못 낸 보류만 다시 판정할 수 있다', () => {
  expect(canRejudge({ status: 'HELD', reason: 'MODEL_BUSY' })).toBe(true);
  expect(canRejudge({ status: 'HELD', reason: 'MODEL_CURRENCY_UNSUPPORTED' })).toBe(false);
  expect(canRejudge({ status: 'BLOCKED', reason: 'HIGH_RISK' })).toBe(false);
});

it('검토 이유 코드를 문장으로 바꾼다', () => {
  expect(reviewReason('NEW_CATEGORY:id_31=chrome 99')).toBe('처음 보는 브라우저 값 (chrome 99)');
});

it('등록하지 못한 이유를 구분해 보여 준다', () => {
  const done = (reason: string | null, state: string, model_version: string | null = null) =>
    registrationText({ state: 'success', result: { state, reason, model_version } });
  expect(done(null, 'registered', '2')).toContain('v2');
  expect(done('champion_changed', 'blocked')).toContain('운영 모델이 바뀌어');
  expect(registrationText({ state: 'not_requested' })).toBe('');
});
