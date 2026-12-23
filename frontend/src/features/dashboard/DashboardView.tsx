import {
  Activity,
  ArrowRight,
  Bell,
  Check,
  ChevronRight,
  Database,
  MailX,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { Alert, Api, Dashboard, Page, Transaction } from '../../shared/api';
import { alertKind, dateTime, labels, score } from '../../shared/format';
import { Heading } from '../../shared/ui/Heading';
import { TransactionTable } from '../transactions/TransactionTable';

type DashboardProps = {
  demo: boolean;
  api: Api;
  transactions: Transaction[];
  alerts: Alert[];
  refreshAlerts: () => Promise<void>;
  top?: ReactNode;
};

export function DashboardView(p: DashboardProps) {
  const [day, setDay] = useState(new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' }).format(new Date())),
    [data, setData] = useState<Dashboard | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [updated, setUpdated] = useState<string | null>(null);
  const [recent, setRecent] = useState<Transaction[]>([]);
  const [latest, setLatest] = useState<Transaction[]>([]);
  const [live, setLive] = useState(false);
  const [revision, refreshNow] = useState(0);
  useEffect(() => {
    if (p.demo || !day) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    // 새 거래가 들어오는 중이면 5초, 조용하면 20초마다 읽음. 탭으로 돌아오면 바로 읽음
    // 5 s while new transactions keep arriving, 20 s when quiet; re-read at once when the tab becomes visible
    let lastTop = -1,
      fast = false;
    const controller = new AbortController();
    async function poll() {
      clearTimeout(timer);
      setBusy(true);
      const init = { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]) };
      try {
        const [summary, page] = await Promise.all([
          p.api<Dashboard>(`/admin/dashboard?day=${day}`, init),
          p.api<Page<Transaction>>('/admin/transactions?limit=100', init),
        ]);
        if (!active) return;
        setData(summary);
        setRecent(page.items.slice(0, 5));
        setLatest(page.items);
        const top = page.items[0]?.transaction_id ?? -1;
        fast = lastTop !== -1 && top !== lastTop;
        lastTop = top;
        setLive(fast);
        setUpdated(new Date().toISOString());
        setError('');
      } catch (e) {
        if (active) setError('집계와 최근 거래 갱신 실패 · ' + (e as Error).message);
      } finally {
        if (active) {
          setBusy(false);
          timer = setTimeout(poll, fast ? 5000 : 20000);
        }
      }
    }
    const onShow = () => {
      if (document.visibilityState === 'visible') void poll();
    };
    document.addEventListener('visibilitychange', onShow);
    void poll();
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
      document.removeEventListener('visibilitychange', onShow);
    };
  }, [day, p.api, p.demo, revision]);
  const load = () => {
    refreshNow((v) => v + 1);
    void p.refreshAlerts().catch((e) => setError(e.message));
  };
  const stats = p.demo
    ? {
        risk_detected_count: p.transactions.filter((t) => t.reason !== 'LOW_RISK' && t.status !== 'HELD').length,
        high_risk_blocked_count: p.transactions.filter((t) => t.reason === 'HIGH_RISK').length,
        confirmed_fraud_count: 0,
        unread_alert_count: p.alerts.filter((a) => !a.read_at).length,
      }
    : data;
  const cards = [
    {
      label: '위험 탐지',
      field: 'risk_detected_count',
      icon: Activity,
      color: 'blue',
      caption: '위험 신호 · 추가 인증 · 고위험 차단',
    },
    {
      label: '고위험 차단',
      field: 'high_risk_blocked_count',
      icon: ShieldAlert,
      color: 'red',
      caption: '차단 기준 이상 즉시 차단만 (이메일 인증 실패 제외)',
    },
    {
      label: '확정 사기',
      field: 'confirmed_fraud_count',
      icon: ShieldCheck,
      color: 'purple',
      caption: '사후 확정 기준 · 모델 판정과 구분',
    },
    {
      label: '미확인 알림',
      field: 'unread_alert_count',
      icon: Bell,
      color: 'orange',
      caption: '이전 날짜 포함 · 이메일 인증 실패 차단 포함',
    },
  ];
  return (
    <>
      <Heading
        title="운영 대시보드"
        subtitle={
          p.demo
            ? '샘플 데이터'
            : live
              ? '새 거래 들어오는 중 · 5초마다 갱신'
              : '선택일 집계 · 최근 거래는 날짜와 무관하게 최신 5건 · 20초마다 자동 갱신 (새 거래가 들어오면 5초)'
        }
      >
        <Link to="/replay" className="secondary">
          과거 거래 재생
        </Link>
        <input
          aria-label="조회 날짜"
          type="date"
          value={day}
          onChange={(e) => {
            if (e.target.value && e.target.value !== day) {
              setDay(e.target.value);
              setData(null);
              setUpdated(null);
            }
          }}
        />
        <button className="secondary" disabled={busy} onClick={load}>
          <RefreshCw size={15} className={busy ? 'spin' : ''} />
          새로고침
        </button>
      </Heading>
      {p.top}
      {p.demo && <p className="fine sample-date">샘플 집계는 날짜 필터와 무관한 화면 예시입니다.</p>}
      {error && <div className="error">{error}</div>}
      <div className="stats">
        {cards.map((c) => (
          <div className="stat" key={c.field}>
            <div>
              <span>{c.label}</span>
              <span className={'stat-icon ' + c.color}>
                <c.icon size={19} />
              </span>
            </div>
            <strong>
              {stats ? stats[c.field as keyof Dashboard].toLocaleString() : busy ? '…' : '—'}
              <small>건</small>
            </strong>
            <p>{c.caption}</p>
          </div>
        ))}
      </div>
      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel-title">
            <div>
              <h2>거래 대응 현황</h2>
              <p>{p.demo ? '샘플 거래의 정책 대응 분포' : '최근 거래 100건의 판정 분포 · 날짜와 무관'}</p>
            </div>
            <span className="subtle-tag">{p.demo ? 'SAMPLE' : 'LATEST 100'}</span>
          </div>
          {p.demo ? (
            <div className="distribution">
              <div className="donut">
                <div>
                  <small>전체 샘플 거래</small>
                  <strong>
                    {p.transactions.length}
                    <span>건</span>
                  </strong>
                </div>
              </div>
              <div className="legend">
                {[
                  ['PROCEED', '#4479f2'],
                  ['AUTH_REQUIRED', '#e9ad4d'],
                  ['BLOCKED', '#e16c77'],
                  ['HELD', '#abb7c8'],
                ].map(([s, color]) => (
                  <div key={s}>
                    <i style={{ background: color }} />
                    <span>{labels[s]}</span>
                    <b>
                      {p.transactions.filter((t) => t.status === s).length}
                      <small>건</small>
                    </b>
                  </div>
                ))}
              </div>
            </div>
          ) : latest.length ? (
            <div className="distribution">
              <div className="donut" style={{ background: donutBg(latest) }}>
                <div>
                  <small>최근 거래</small>
                  <strong>
                    {latest.length}
                    <span>건</span>
                  </strong>
                </div>
              </div>
              <div className="legend">
                {[
                  ['PROCEED', '#4479f2'],
                  ['AUTH_REQUIRED', '#e9ad4d'],
                  ['BLOCKED', '#e16c77'],
                  ['HELD', '#abb7c8'],
                ].map(([s, color]) => (
                  <div key={s}>
                    <i style={{ background: color }} />
                    <span>{labels[s]}</span>
                    <b>
                      {latest.filter((t) => t.status === s).length}
                      <small>건</small>
                    </b>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="empty">
              {busy
                ? '거래 조회 중…'
                : '아직 들어온 거래가 없습니다. 과거 거래 재생에서 결제 API로 보내기를 누르면 채워집니다.'}
            </div>
          )}
          <div className="panel-foot">
            <ShieldCheck size={15} />
            정책 판정은 서버의 상태와 사유를 기준으로 표시합니다.
            {!p.demo && ' 날짜별 판정 분포 API가 없어서 거래 목록 최신 100건으로 셉니다.'}
          </div>
        </section>
        <section className="panel risk-panel">
          <div className="panel-title">
            <div>
              <h2>
                <span className="dot red-dot" />
                고위험 알림
              </h2>
              <p>우선 확인이 필요한 차단 거래</p>
            </div>
            <Link to="/admin/alerts">
              전체 보기 <ChevronRight size={14} />
            </Link>
          </div>
          <div className="alert-preview">
            {p.alerts
              .filter((a) => !a.read_at)
              .slice(0, 3)
              .map((a) => (
                <Link
                  to={`/admin/transactions/${a.transaction_id}`}
                  key={a.alert_id}
                  className={`alert-${alertKind(a.reason).cls}`}
                >
                  <span className="alert-symbol">
                    {alertKind(a.reason).cls === 'otp' ? <MailX size={19} /> : <ShieldAlert size={19} />}
                  </span>
                  <div>
                    <strong>
                      {alertKind(a.reason).cls === 'otp' ? '이메일 인증 실패' : '고위험 거래 감지'}{' '}
                      <span>#{a.transaction_id}</span>
                    </strong>
                    <p>
                      {labels[a.reason] || a.reason} · {dateTime(a.created_at)}
                    </p>
                  </div>
                  <b>
                    {score(a.risk_score)}
                    <small>위험 점수</small>
                  </b>
                  <ChevronRight size={16} />
                </Link>
              ))}
            {!p.alerts.some((a) => !a.read_at) && (
              <div className="empty">
                <Check size={27} />
                <p>미확인 알림이 없습니다.</p>
              </div>
            )}
          </div>
          <div className="panel-foot">
            <RefreshCw size={14} />
            20초 간격 자동 조회 · 요청 완료 후 다음 갱신
          </div>
        </section>
      </div>
      <section className="panel recent">
        <div className="panel-title">
          <div>
            <h2>최근 거래</h2>
            <p>거래별 위험 점수와 최신 대응 상태를 확인하세요.</p>
          </div>
          <Link to="/admin/transactions">
            모든 거래 <ArrowRight size={15} />
          </Link>
        </div>
        {p.demo ? (
          <TransactionTable items={p.transactions.slice(0, 5)} />
        ) : busy && !recent.length ? (
          <div className="empty">거래 조회 중…</div>
        ) : (
          <TransactionTable items={recent} />
        )}
      </section>
      <div className="bottom-strip">
        <div>
          <Database size={18} />
          <span>
            모델 버전 <b>{p.demo ? '미확인 (샘플)' : '거래별 응답 참조'}</b>
          </span>
        </div>
        <div>
          <SlidersHorizontal size={18} />
          <span>
            정책 버전 <b>{p.demo ? 'draft-v1-block-81 (샘플)' : '거래별 응답 참조'}</b>
          </span>
        </div>
        {!p.demo && <small>마지막 성공 {dateTime(updated)}</small>}
      </div>
    </>
  );
}
/** 실제 판정 비율로 도넛 색 나눔 / Donut colours from real status shares */
function donutBg(items: Transaction[]) {
  let at = 0;
  const parts = (
    [
      ['PROCEED', '#4479f2'],
      ['AUTH_REQUIRED', '#e9ad4d'],
      ['BLOCKED', '#e16c77'],
      ['HELD', '#abb7c8'],
    ] as const
  ).map(([s, c]) => {
    const w = (items.filter((t) => t.status === s).length / items.length) * 100,
      from = at;
    at += w;
    return `${c} ${from}% ${at}%`;
  });
  return `conic-gradient(${parts.join(',')})`;
}
