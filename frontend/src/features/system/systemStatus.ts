import { useCallback, useEffect, useRef, useState } from 'react';
import { type Api, type Page, type Transaction } from '../../shared/api';

/** 연결 점검: 화면별 API와 상태 / Connection check */
/* ───────── 시스템 상태 (연결 점검 개편) / System status ─────────
 * 이미 있는 API만 30초마다 불러 정상·주의·중단을 판정한다. 새 백엔드 API 없음.
 * Polls existing APIs every 30s; no new backend endpoints. */
export type CheckState = 'ok' | 'warn' | 'down' | 'idle';
export type Check = {
  key: string;
  name: string;
  desc: string;
  api: string;
  state: CheckState;
  value: string;
  ms: number | null;
  downSince: number | null;
};
export type SystemStatus = {
  checks: Check[];
  busy: boolean;
  checkedAt: number | null;
  recovered: string;
  run: () => Promise<void>;
};
const SLOW_MS = 2000;
const CHECK_DEFS: {
  key: string;
  name: string;
  desc: string;
  api: string;
  path: string;
  read: (j: unknown) => string;
}[] = [
  {
    key: 'server',
    name: '결제 서버',
    desc: 'FastAPI · 결제 받고 판정 돌려줌',
    api: 'GET /health',
    path: '/health',
    read: (j) => {
      if ((j as { status?: string } | null)?.status !== 'ok') throw new Error('Health check failed');
      return '응답 정상';
    },
  },
  {
    key: 'db',
    name: 'DB',
    desc: 'MySQL · 거래·알림·인증 기록',
    api: 'GET /health/ready',
    path: '/health/ready',
    read: () => '준비 완료',
  },
  {
    key: 'model',
    name: '위험 점수 모델',
    desc: 'LightGBM · 판정에 쓰는 모델',
    api: '최근 거래의 model_version',
    path: '/admin/transactions?limit=1',
    read: (j) => {
      const t = (j as Page<Transaction>).items[0];
      return t ? `${t.model_version || '버전 미확인'} · ${t.policy_version || '정책 미확인'}` : '아직 판정 없음';
    },
  },
  {
    key: 'login',
    name: '관리자 로그인',
    desc: '세션 · 60분 뒤 만료',
    api: 'GET /admin/me',
    path: '/admin/me',
    read: (j) => `${(j as { username?: string }).username || '관리자'} 로그인 중`,
  },
  {
    key: 'data',
    name: '거래 · 알림 조회',
    desc: '대시보드 · 거래 내역 · 알림',
    api: 'GET /admin/dashboard',
    path: '/admin/dashboard',
    read: (j) => {
      const d = j as { risk_detected_count?: number; unread_alert_count?: number };
      return `위험 감지 ${d.risk_detected_count ?? 0} · 미확인 알림 ${d.unread_alert_count ?? 0}`;
    },
  },
  {
    key: 'review',
    name: '재학습 검토 대상',
    desc: '처음 보는 값이 들어온 거래',
    api: 'GET /admin/transactions?review_only=true',
    path: '/admin/transactions?limit=25&review_only=true',
    read: (j) => `검토 대상 ${(j as Page<Transaction>).items.length}건 (미확정)`,
  },
];
export const PENDING_DEFS: { key: string; name: string; desc: string; value: string }[] = [
  { key: 'mail', name: '이메일 발송', desc: 'SMTP · 발송 상태 조회 미연동', value: '발송 가능 여부 미확인' },
  { key: 'mlflow', name: 'MLflow', desc: '모델 기록 · @champion', value: '—' },
  { key: 'airflow', name: 'Airflow', desc: '재학습 · 감시 DAG 실행', value: '—' },
  { key: 'evidently', name: 'Evidently', desc: '드리프트 감시 결과', value: '—' },
];

/** 콘솔 전체에서 한 번만 돌리는 상태 검사 / Shared status polling for the console */
export function useSystemStatus(demo: boolean, api: Api): SystemStatus {
  const [checks, setChecks] = useState<Check[]>(() =>
    CHECK_DEFS.map((d) => ({
      key: d.key,
      name: d.name,
      desc: d.desc,
      api: d.api,
      state: 'idle',
      value: '확인 중…',
      ms: null,
      downSince: null,
    })),
  );
  const [busy, setBusy] = useState(false),
    [checkedAt, setCheckedAt] = useState<number | null>(null),
    [recovered, setRecovered] = useState('');
  const prev = useRef<Check[]>([]);
  const run = useCallback(async () => {
    setBusy(true);
    const out = await Promise.all(
      CHECK_DEFS.map(async (d): Promise<Check> => {
        const base = { key: d.key, name: d.name, desc: d.desc, api: d.api };
        const old = prev.current.find((c) => c.key === d.key);
        if (demo) return { ...base, state: 'idle', value: '샘플 모드 (서버 없음)', ms: null, downSince: null };
        const t0 = performance.now();
        try {
          const j = await api<unknown>(d.path);
          const ms = Math.round(performance.now() - t0);
          return { ...base, state: ms > SLOW_MS ? 'warn' : 'ok', value: d.read(j), ms, downSince: null };
        } catch (e) {
          const st = (e as { status?: number }).status;
          return {
            ...base,
            state: 'down',
            value: st
              ? `${st} 오류`
              : e instanceof Error && e.message === 'Health check failed'
                ? '정상 상태 미확인'
                : '응답 없음',
            ms: null,
            downSince: old?.downSince ?? Date.now(),
          };
        }
      }),
    );
    const back = out
      .filter((c) => c.state === 'ok' && prev.current.find((o) => o.key === c.key)?.state === 'down')
      .map((c) => {
        const o = prev.current.find((x) => x.key === c.key)!;
        return `${c.name} 복구됨 (중단 ${fmtDur(Date.now() - (o.downSince ?? Date.now()))})`;
      });
    setRecovered(back.join(' · '));
    prev.current = out;
    setChecks(out);
    setCheckedAt(Date.now());
    setBusy(false);
  }, [demo, api]);
  useEffect(() => {
    let stop = false,
      timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      await run();
      if (!stop) timer = setTimeout(loop, 30000);
    };
    void loop();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [run]);
  return { checks, busy, checkedAt, recovered, run };
}
export function fmtDur(ms: number) {
  const s = Math.max(1, Math.round(ms / 1000));
  return s < 60 ? `${s}초` : `${Math.round(s / 60)}분`;
}
export function fmtAgo(t: number | null) {
  if (!t) return '확인 전';
  const s = Math.round((Date.now() - t) / 1000);
  return s < 5 ? '방금 확인' : s < 60 ? `${s}초 전 확인` : `${Math.round(s / 60)}분 전 확인`;
}
export const STATE_TEXT: Record<CheckState, string> = {
  ok: '● 정상',
  warn: '● 주의',
  down: '● 중단',
  idle: '○ 확인 전',
};
export function counts(checks: Check[]) {
  return {
    ok: checks.filter((c) => c.state === 'ok').length,
    warn: checks.filter((c) => c.state === 'warn').length,
    down: checks.filter((c) => c.state === 'down').length,
  };
}
