export type Transaction = {
  transaction_id: number;
  risk_score: number | null;
  status: string;
  reason: string;
  model_version: string | null;
  policy_version: string | null;
  authentication: { method: string; status: string; attempt: number; expires_at: string | null } | null;
  review_reasons?: string[];
  review_model_version?: string | null;
  review_detected_at?: string | null;
  label_status?: 'pending' | 'confirmed';
  is_fraud?: boolean | null;
  labeled_at?: string | null;
};
// Alert responses contain the decision snapshot, not model/authentication details.
export type Alert = Pick<Transaction, 'transaction_id' | 'risk_score' | 'status' | 'reason'> & {
  alert_id: number;
  created_at: string;
  read_at: string | null;
};
export type Dashboard = {
  risk_detected_count: number;
  high_risk_blocked_count: number;
  confirmed_fraud_count: number;
  unread_alert_count: number;
};
export type Page<T> = { items: T[]; next_before_id: number | null };
export type User = { username: string; password_change_required?: boolean };
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch('/api' + path, {
      ...init,
      signal: init.signal ?? AbortSignal.timeout(15000),
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...init.headers },
    });
  } catch {
    throw new ApiError(0, '서버에 연결할 수 없거나 응답 시간이 초과되었습니다. 다시 시도해 주세요.');
  }
  if (!response.ok) {
    const messages: Record<number, string> = {
      401: '세션이 만료되었거나 로그인 정보가 올바르지 않습니다.',
      403: '이 작업을 수행할 권한이 없습니다.',
      404: '요청한 항목 또는 API를 찾을 수 없습니다.',
      409: '요청이 충돌했습니다. 기존 거래를 확인해 주세요.',
      422: '입력값을 확인해 주세요.',
      503: '서비스가 일시적으로 이용 불가합니다.',
    };
    throw new ApiError(
      response.status,
      messages[response.status] || '서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.',
    );
  }
  if (response.status === 204) return undefined as T;
  if (!response.headers.get('content-type')?.includes('application/json'))
    throw new ApiError(502, 'API 응답 형식이 올바르지 않습니다. 백엔드 연동을 확인해 주세요.');
  return response.json();
}
export type Api = <T>(path: string, init?: RequestInit) => Promise<T>;

/** 백엔드가 받는 Idempotency-Key(32자리 16진수) */
export const newRequestKey = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');
