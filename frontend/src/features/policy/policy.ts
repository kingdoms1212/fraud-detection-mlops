export type Points = { signal: number; auth: number; block: number };
export type Policy = Points & {
  id: number;
  policy_version: string;
  changed_by: string;
  reason: string;
  created_at: string | null;
};

/** 저장할 수 없는 이유. 서버도 같은 규칙으로 다시 확인한다 */
export function pointsError(next: Points, current: Points): string {
  const values = [next.signal, next.auth, next.block];
  if (values.some((v) => !Number.isInteger(v) || v < 1 || v > 100)) return '기준은 1~100 사이 정수로 입력해 주세요.';
  if (!(next.signal < next.auth && next.auth < next.block)) return '위험 신호 < 추가 인증 < 차단 순서로 커야 합니다.';
  if (values.join() === [current.signal, current.auth, current.block].join()) return '현재 기준과 같습니다.';
  return '';
}

/** 기준 점수로 나눈 네 구간. 기준과 같은 점수는 위 구간에 들어간다 */
export function bands({ signal, auth, block }: Points): [string, string, string][] {
  return [
    [`0~${signal - 1}`, '정상 진행', 'ok'],
    [signal === auth - 1 ? `${signal}` : `${signal}~${auth - 1}`, '위험 신호 (진행)', 'sig'],
    [auth === block - 1 ? `${auth}` : `${auth}~${block - 1}`, '추가 본인 확인', 'auth'],
    [block === 100 ? '100' : `${block}~100`, '즉시 차단', 'blk'],
  ];
}
