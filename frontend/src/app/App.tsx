import { PaymentCheck } from '../features/payment/PaymentCheck';
import { Shield } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { Login } from '../features/session/Login';
import { PasswordChange } from '../features/session/PasswordChange';
import { ApiError, User, request } from '../shared/api';
import { initialAlerts, initialTransactions } from '../shared/sampleData';
import { Console } from './Console';

export function App() {
  const [user, setUser] = useState<User | null>(null),
    [checking, setChecking] = useState(true),
    [demo, setDemo] = useState(false),
    [sessionError, setSessionError] = useState('');
  const [transactions, setTransactions] = useState(initialTransactions),
    [alerts, setAlerts] = useState(initialAlerts);
  const navigate = useNavigate();
  useEffect(() => {
    let active = true;
    request<User>('/admin/me')
      .then((u) => {
        if (active) setUser(u);
      })
      .catch((e) => {
        if (active && e.status !== 401) setSessionError(e.message);
      })
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, []);
  const api = useCallback(
    async <T,>(path: string, init?: RequestInit): Promise<T> => {
      try {
        return await request<T>(path, init);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          setUser(null);
          setSessionError(e.message);
          navigate('/admin/login', { replace: true });
        }
        throw e;
      }
    },
    [navigate],
  );
  const enterDemo = () => {
    setDemo(true);
    setUser({ username: '샘플 뷰어' });
    setSessionError('');
    navigate('/admin');
  };
  const logout = async () => {
    if (!demo) await api('/admin/logout', { method: 'POST' });
    setUser(null);
    setDemo(false);
    setAlerts(initialAlerts);
    setTransactions(initialTransactions);
    navigate('/admin/login', { replace: true });
  };
  if (checking)
    return (
      <div className="center">
        <Shield size={38} />
        <p>관리자 세션 확인 중…</p>
      </div>
    );
  if (!user)
    return (
      <Routes>
        <Route path="/payment" element={<PaymentCheck />} />
        <Route
          path="/admin/login"
          element={
            <Login
              error={sessionError}
              onDemo={enterDemo}
              onLogin={async (username, password) => {
                const u = await request<User>('/admin/login', {
                  method: 'POST',
                  body: JSON.stringify({ username, password }),
                });
                setUser(u);
                setSessionError('');
                navigate('/admin');
              }}
            />
          }
        />
        <Route path="*" element={<Navigate to="/admin/login" replace />} />
      </Routes>
    );
  if (user.password_change_required)
    return <PasswordChange api={api} done={() => setUser({ ...user, password_change_required: false })} />;
  return (
    <Console
      demo={demo}
      user={user}
      logout={logout}
      api={api}
      transactions={transactions}
      alerts={alerts}
      setAlerts={setAlerts}
      onCreate={(t) => {
        setTransactions((ts) => [t, ...ts]);
        if (t.reason === 'HIGH_RISK')
          setAlerts((as) => [
            { ...t, alert_id: Date.now(), created_at: new Date().toISOString(), read_at: null },
            ...as,
          ]);
      }}
    />
  );
}
