import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { newRequestKey, type Api, ApiError } from '../../shared/api';
import { dateTime } from '../../shared/format';
import { Tag } from '../../shared/ui/Tag';
import { bands, pointsError, type Points, type Policy } from './policy';

const PATH = '/admin/policy';
const FIELDS: [keyof Points, string][] = [
  ['signal', '위험 신호 시작 점수'],
  ['auth', '추가 인증 시작 점수'],
  ['block', '차단 시작 점수'],
];

/** 결제 판정에 쓰는 점수 기준을 보고 바꾸는 화면 */
export function PolicyView({ demo, api }: { demo: boolean; api: Api }) {
  const [current, setCurrent] = useState<Policy>();
  const [history, setHistory] = useState<Policy[]>([]);
  const [points, setPoints] = useState<Points>({ signal: 51, auth: 71, block: 81 });
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');
  // 응답을 못 받고 다시 눌러도 한 번만 바뀌게 같은 내용에는 같은 키를 쓴다
  const pending = useRef<{ body: string; key: string } | null>(null);

  const load = useCallback(async () => {
    const data = await api<{ current: Policy; history: Policy[] }>(PATH);
    setCurrent(data.current);
    setHistory(data.history);
    setPoints({ signal: data.current.signal, auth: data.current.auth, block: data.current.block });
  }, [api]);
  useEffect(() => {
    if (!demo) load().catch((e) => setError((e as Error).message));
  }, [demo, load]);

  if (demo)
    return (
      <>
        <Title />
        <p className="o-note">관리자 로그인 후 현재 점수 기준을 확인하고 바꿀 수 있습니다.</p>
      </>
    );
  if (!current)
    return (
      <>
        <Title />
        {error ? <p className="error">{error}</p> : <div className="empty">점수 기준 조회 중…</div>}
      </>
    );

  const problem = pointsError(points, current) || (reason.trim() ? '' : '변경 사유를 입력해 주세요.');

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (problem || busy || !current) return;
    const body = JSON.stringify({ expected_id: current.id, ...points, reason: reason.trim() });
    if (pending.current?.body !== body) pending.current = { body, key: newRequestKey() };
    setBusy(true);
    setError('');
    setSaved('');
    try {
      const next = await api<Policy>(PATH, {
        method: 'POST',
        headers: { 'Idempotency-Key': pending.current.key },
        body,
      });
      pending.current = null;
      setReason('');
      setSaved(`${next.policy_version} 기준을 적용했습니다. 이후 들어오는 결제부터 이 기준으로 판정합니다.`);
      await load();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        pending.current = null;
        setError('다른 관리자가 먼저 기준을 바꿨습니다. 새 기준을 확인한 뒤 다시 입력해 주세요.');
        await load().catch(() => undefined);
      } else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Title />
      <div className="o-grid2">
        <section className="o-card">
          <div className="o-hd">
            <h2>현재 기준</h2>
            <Tag kind="live" title={`GET ${PATH}`} />
          </div>
          <Bands points={current} />
          <p className="o-source">
            {current.policy_version} · {current.changed_by} · {dateTime(current.created_at)}
          </p>
          <p className="o-muted">
            51·71·81은 데이터 분포를 보고 정한 초기 기준입니다. 기준을 바꾸면 이전 기준으로 비교한 재학습 후보는 등록할
            수 없고 다시 비교해야 합니다.
          </p>
        </section>
        <form className="o-card" onSubmit={submit}>
          <div className="o-hd">
            <h2>기준 변경</h2>
          </div>
          {FIELDS.map(([name, label]) => (
            <label className="o-field" key={name}>
              {label}
              <input
                type="number"
                min={1}
                max={100}
                step={1}
                required
                value={Number.isNaN(points[name]) ? '' : points[name]}
                onChange={(e) => setPoints({ ...points, [name]: e.target.valueAsNumber })}
              />
            </label>
          ))}
          {!pointsError(points, current) && <Bands points={points} />}
          <label className="o-field">
            변경 사유
            <textarea rows={2} maxLength={500} required value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <p className="o-muted">{problem || '저장하면 바로 결제 판정에 적용되고 이력에 남습니다.'}</p>
          <button className="primary full" disabled={!!problem || busy}>
            {busy ? '적용 중…' : '기준 적용'}
          </button>
          {saved && <p role="status">{saved}</p>}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </form>
      </div>
      <section className="o-card">
        <div className="o-hd">
          <h2>변경 이력</h2>
          <small>최근 25건</small>
        </div>
        <div className="o-table">
          <table>
            <thead>
              <tr>
                <th>적용 시각</th>
                <th>위험 신호 · 추가 인증 · 차단</th>
                <th>담당자</th>
                <th>사유</th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.id}>
                  <td>{dateTime(item.created_at)}</td>
                  <td>
                    {item.signal} · {item.auth} · {item.block}
                  </td>
                  <td>{item.changed_by}</td>
                  <td>{item.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function Title() {
  return (
    <div className="o-top">
      <div>
        <h1>점수 기준</h1>
        <p className="o-sub">모델이 준 위험 점수를 어떤 처리로 연결할지 정합니다.</p>
      </div>
    </div>
  );
}

function Bands({ points }: { points: Points }) {
  return (
    <ul className="o-bands">
      {bands(points).map(([range, text, kind]) => (
        <li key={kind} className={kind}>
          <b>{range}</b>
          {text}
        </li>
      ))}
    </ul>
  );
}
