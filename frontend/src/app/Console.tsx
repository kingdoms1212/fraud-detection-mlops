import { PolicyView } from '../features/policy/PolicyView';
import { PaymentCheck } from '../features/payment/PaymentCheck';
import {
  Activity,
  Bell,
  CreditCard,
  Database,
  Gauge,
  LayoutDashboard,
  LogOut,
  Scale,
  Shield,
  ShieldAlert,
  SlidersHorizontal,
  X,
  Zap,
} from 'lucide-react';
import React, { useCallback, useEffect, useState } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AlertsView } from '../features/alerts/AlertsView';
import { DashboardView } from '../features/dashboard/DashboardView';
import { PipelineStrip } from '../features/dashboard/PipelineStrip';
import { TodoBanner } from '../features/dashboard/TodoBanner';
import { DriftView } from '../features/drift/DriftView';
import { LiveComparison, useCurrentModel, useLatestComparison } from '../features/models/LiveModelMetrics';
import { ModelView } from '../features/models/ModelView';
import { ErrorCostView, ModelHealthStrip, defaultCosts } from '../features/performance/ModelErrors';
import { Replay } from '../features/replay/Replay';
import { RetrainingReview } from '../features/retraining/RetrainingReview';
import { ConnectionView } from '../features/system/ConnectionView';
import { StatusTicker } from '../features/system/StatusTicker';
import { useSystemStatus } from '../features/system/systemStatus';
import { Detail } from '../features/transactions/TransactionDetail';
import { Transactions } from '../features/transactions/Transactions';
import { Alert, Page, Transaction, User, type Api } from '../shared/api';
import { POLICY_BANDS_LABEL } from '../shared/format';

export type ConsoleProps = {
  demo: boolean;
  user: User;
  logout: () => Promise<void>;
  api: Api;
  transactions: Transaction[];
  alerts: Alert[];
  setAlerts: React.Dispatch<React.SetStateAction<Alert[]>>;
  onCreate: (t: Transaction) => void;
};
export function Console(p: ConsoleProps) {
  const [remoteAlerts, setRemoteAlerts] = useState<Alert[]>([]),
    [error, setError] = useState('');
  const alerts = p.demo ? p.alerts : remoteAlerts;
  const refresh = useCallback(async () => {
    if (!p.demo) {
      const data = await p.api<Page<Alert>>('/admin/alerts?unread_only=false&limit=25');
      setRemoteAlerts([...new Map(data.items.map((a) => [a.alert_id, a])).values()]);
    }
  }, [p.demo, p.api]);
  useEffect(() => {
    let stopped = false,
      timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        await refresh();
      } catch (e) {
        if (!stopped) setError((e as Error).message);
      }
      if (!stopped) timer = setTimeout(poll, 20000);
    };
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [refresh]);
  const read = async (id: number) => {
    if (p.demo)
      p.setAlerts((as) =>
        as.map((a) => (a.alert_id === id ? { ...a, read_at: a.read_at || new Date().toISOString() } : a)),
      );
    else {
      await p.api(`/admin/alerts/${id}/read`, { method: 'POST' });
      await refresh();
    }
  };
  const unread = alerts.filter((a) => !a.read_at).length;
  const status = useSystemStatus(p.demo, p.api);
  // 모델 관리·성능 비용 화면에서만 재학습 비교 결과와 운영 모델을 조회 / Poll comparison and current model only on the screens that use them
  const path = useLocation().pathname;
  const comparison = useLatestComparison(p.api, !p.demo && ['/admin/models', '/admin/errors'].includes(path));
  const currentModel = useCurrentModel(p.api, !p.demo && path === '/admin/models');
  const [costs, setCosts] = useState(defaultCosts);
  const nav = (to: string, icon: React.ReactNode, text: string, badge?: number, end = false) => (
    <NavLink to={to} end={end}>
      {icon}
      <span>{text}</span>
      {!!badge && <b>{badge}</b>}
    </NavLink>
  );
  return (
    <div className="o-app">
      <aside className="o-side">
        <Link className="o-logo" to="/admin">
          <i>F</i>fraud-detection-mlops
        </Link>
        <div className="o-grp">운영</div>
        <nav>
          {nav('/admin', <LayoutDashboard size={17} />, '대시보드', 0, true)}
          {nav('/admin/transactions', <CreditCard size={17} />, '거래 내역')}
          {nav('/admin/alerts', <Bell size={17} />, '고위험 알림', unread)}
        </nav>
        <div className="o-grp">모델</div>
        <nav>
          {nav('/admin/drift', <Activity size={17} />, '드리프트')}
          {nav('/admin/review', <ShieldAlert size={17} />, '재학습 검토')}
          {nav('/admin/models', <Database size={17} />, '모델 관리')}
          {nav('/admin/errors', <Scale size={17} />, '성능·비용 분석')}
        </nav>
        <div className="o-grp">테스트</div>
        <nav>
          {nav('/replay', <Activity size={17} />, '거래 재생 스트림')}
          {nav('/payment', <Zap size={17} />, '모의 결제')}
        </nav>
        <div className="o-grp">관리</div>
        <nav>
          {nav('/admin/policy', <Gauge size={17} />, '점수 기준')}
          {nav(
            '/admin/connections',
            <SlidersHorizontal size={17} />,
            '시스템 상태',
            status.checks.filter((c) => c.state === 'down').length,
          )}
        </nav>
        <div className="o-who">
          <span className="o-av">{p.user.username.slice(0, 1).toUpperCase()}</span>
          <div>
            <b>{p.user.username}</b>
            <small>{p.demo ? '샘플 모드' : 'API 연결 모드'}</small>
          </div>
          <button title="로그아웃" className="icon-button" onClick={() => p.logout().catch((e) => setError(e.message))}>
            <LogOut size={16} />
          </button>
        </div>
      </aside>
      <main className="o-main">
        {p.demo && (
          <div className="o-mode">
            <Shield size={14} />
            샘플 데이터 미리보기입니다(실제 API 응답 아님). 정책 {POLICY_BANDS_LABEL}.
          </div>
        )}
        {error && (
          <div className="error" role="alert">
            {error}
            <button onClick={() => setError('')} aria-label="오류 닫기">
              <X size={14} />
            </button>
          </div>
        )}
        <Routes>
          <Route
            path="/admin"
            element={
              <DashboardView
                demo={p.demo}
                api={p.api}
                transactions={p.transactions}
                alerts={alerts}
                refreshAlerts={refresh}
                top={
                  <>
                    <TodoBanner demo={p.demo} api={p.api} alerts={alerts} />
                    <PipelineStrip status={status} demo={p.demo} api={p.api} />
                    <ModelHealthStrip a={costs} apply={setCosts} />
                  </>
                }
              />
            }
          />
          <Route
            path="/admin/transactions"
            element={<Transactions demo={p.demo} api={p.api} samples={p.transactions} />}
          />
          <Route
            path="/admin/transactions/:id"
            element={<Detail demo={p.demo} api={p.api} samples={p.transactions} alerts={alerts} read={read} />}
          />
          <Route
            path="/admin/alerts"
            element={<AlertsView demo={p.demo} api={p.api} alerts={alerts} read={read} refresh={refresh} />}
          />
          <Route
            path="/admin/review"
            element={
              <>
                <RetrainingReview demo={p.demo} api={p.api}>
                  {(selection) => (
                    <Transactions demo={p.demo} api={p.api} samples={p.transactions} reviewMode selection={selection} />
                  )}
                </RetrainingReview>
              </>
            }
          />
          <Route
            path="/admin/errors"
            element={
              <>
                {comparison.run && <LiveComparison run={comparison.run} view="cost" />}
                {!p.demo && !comparison.run && (
                  <p className="o-note">{comparison.message} · 아래는 고정 백테스트 자료입니다.</p>
                )}
                <ErrorCostView a={costs} apply={setCosts} />
              </>
            }
          />
          <Route
            path="/admin/models"
            element={
              <ModelView
                username={p.user.username}
                api={p.api}
                demo={p.demo}
                model={currentModel}
                run={comparison.run}
                message={comparison.message}
              />
            }
          />
          <Route path="/admin/drift" element={<DriftView demo={p.demo} api={p.api} />} />
          <Route path="/admin/policy" element={<PolicyView demo={p.demo} api={p.api} />} />
          <Route path="/admin/connections" element={<ConnectionView status={status} />} />
          <Route path="/replay" element={<Replay />} />
          <Route path="/payment" element={<PaymentCheck />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Routes>
        <footer className="o-foot">
          fraud-detection-mlops · 조회 기준 Asia/Seoul · <span className="o-tag live">연결됨</span> 서버 응답{' '}
          <span className="o-tag example">예시</span> 설명용 자료 <span className="o-tag backend">미연동</span> 아직
          연결되지 않은 기능
        </footer>
      </main>
      <StatusTicker status={status} />
    </div>
  );
}
