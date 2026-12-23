// 팀 정책(backend/main.py choose_action, ml/config.py POLICY_BANDS): 표시 점수 = floor(확률 x 100), 0~100 정수.
// 50 미만 정상 / 51~70 정상+위험 신호 / 71~80 PASS 추가 인증 / 81 이상 차단. 반올림하지 않아 80.9가 81로 보이지 않는다.
export const POLICY_BANDS_LABEL = '0~50 정상 · 51~70 정상+위험 신호 · 71~80 PASS 추가 인증 · 81~100 차단';
export const score = (n: number | null) => (n === null ? '점수 없음' : String(Math.floor(n + 1e-9)));
export const dateTime = (s: string | null) =>
  s
    ? new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'medium' }).format(
        new Date(s),
      )
    : '—';
export const labels: Record<string, string> = {
  PROCEED: '정상 진행',
  BLOCKED: '차단',
  AUTH_REQUIRED: '추가 인증',
  AUTH_RETRY_AVAILABLE: '재인증 가능',
  HELD: '보류',
  HIGH_RISK: '고위험 즉시 차단',
  EMAIL_OTP_REQUIRED: '이메일 인증번호 확인 필요',
  EMAIL_OTP_RETRY: '이메일 인증번호 다시 보냄',
  EMAIL_OTP_VERIFIED: '이메일 인증 성공',
  EMAIL_OTP_FAILED: '인증번호 5회 틀림',
  EMAIL_OTP_EXPIRED: '인증 시간 만료 (다시 받은 번호까지)',
  LOW_RISK: '정상 거래',
  RISK_SIGNAL: '위험 신호 감지',
  STEP_UP_AUTH: '추가 본인 확인 필요',
  MODEL_CURRENCY_UNSUPPORTED: '지원하지 않는 통화',
};

Object.assign(labels, {
  PASS_REQUIRED: '추가 본인 확인 필요',
  PASS_RETRY: '본인 확인 재시도',
  PASS_EXPIRED: '본인 확인 만료',
  PASS_VERIFIED: '본인 확인 완료',
  PASS_FAILED: '본인 확인 실패',
  PASS_UNAVAILABLE: '인증 서비스 이용 불가',
  MODEL_LOAD_FAILED: '모델 불러오기 실패',
  INVALID_MODEL_SCORE: '유효하지 않은 모델 점수',
  PREDICTION_FAILED: '모델 예측 실패',
  CUSTOMER_AUTH_NEEDED: '고객 추가 인증 필요',
  MODEL_BUSY: '모델 처리 중',
  MODEL_UNAVAILABLE: '모델 이용 불가',
  PREDICTION_TIMEOUT: '모델 예측 시간 초과',
});
/** 알림 구분: 81점 즉시 차단 / 이메일 인증 실패 / Alert kind by decision reason */
export const alertKind = (reason: string) =>
  reason.startsWith('EMAIL_OTP_')
    ? { cls: 'otp', text: '이메일 인증 실패' }
    : { cls: 'high', text: '고위험 즉시 차단' };
