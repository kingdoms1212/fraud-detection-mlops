import { Transaction } from '../../shared/api';

/** 재학습 검토 화면에서 고른 거래 */
export type ReviewSelection = { ids: number[]; toggle: (id: number) => void };

/** 목록 종류별 조회 조건과 안내 문구 */
export type ListKind = 'all' | 'pattern' | 'missed' | 'blocked';
export const LISTS: Record<ListKind, { label: string; query: string; note: string }> = {
  all: { label: '전체 거래', query: '', note: '' },
  pattern: {
    label: '새 패턴 검토 대상',
    query: '&review_only=true',
    note: '처음 보는 값이 들어온 거래 · 결제 판정과 별도',
  },
  missed: { label: '놓친 사기', query: '&mistake=missed_fraud', note: '정상으로 진행했지만 사기로 확정된 거래' },
  blocked: { label: '잘못 막은 정상', query: '&mistake=blocked_normal', note: '차단했지만 정상으로 확정된 거래' },
};

/** 새 패턴 검토 이유 코드를 화면 문구로 바꿈 / Turn a review reason code into display text */
const REVIEW_FIELDS: Record<string, string> = {
  id_31: '브라우저',
  DeviceInfo: '기기 정보',
  id_33: '화면 해상도',
  id_30: '운영체제',
  card1: '카드 식별 그룹',
};
export function reviewReason(code: string) {
  const m = /^NEW_CATEGORY:([^=]+)=(.*)$/.exec(code);
  return m ? `처음 보는 ${REVIEW_FIELDS[m[1]] || m[1]} 값 (${m[2]})` : code;
}
/** 확정 여부 표시: pending=미확정, confirmed+true=사기 확정, confirmed+false=정상 확정 / Label status text */
export function labelText(t: Transaction) {
  return t.label_status === 'confirmed'
    ? t.is_fraud
      ? '사기 확정'
      : '정상 확정'
    : t.label_status === 'pending'
      ? '미확정'
      : '제공되지 않음';
}

/** 점수를 못 낸 일시적인 이유로 보류된 거래인지 (backend/features/payments/decision.py 와 같은 목록) */
const TEMPORARY_FAILURES = [
  'MODEL_BUSY',
  'PREDICTION_TIMEOUT',
  'MODEL_UNAVAILABLE',
  'MODEL_LOAD_FAILED',
  'PREDICTION_FAILED',
  'INVALID_MODEL_SCORE',
];
export const canRejudge = (t: Pick<Transaction, 'status' | 'reason'>) =>
  t.status === 'HELD' && TEMPORARY_FAILURES.includes(t.reason);
