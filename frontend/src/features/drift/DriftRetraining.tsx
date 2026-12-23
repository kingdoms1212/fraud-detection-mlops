import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { newRequestKey, type Api } from '../../shared/api';
import type { DriftState } from './DriftMonitor';

/** 분포 변화가 조치 기준을 넘었을 때만 보이는 재학습 요청 */
export function DriftRetraining({ api, state: { data } }: { api: Api; state: DriftState }) {
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [accepted, setAccepted] = useState('');
  const pending = useRef<{ body: string; key: string } | null>(null);
  if (!data?.report_run_id || !data.action_fields?.length) return null;
  const drift_run_id = data.report_run_id;

  async function submit() {
    const body = JSON.stringify({ drift_run_id, reason: reason.trim() });
    if (pending.current?.body !== body) pending.current = { body, key: newRequestKey() };
    setBusy(true);
    setError('');
    try {
      const run = await api<{ dag_run_id: string }>('/admin/retraining/requests', {
        method: 'POST',
        headers: { 'Idempotency-Key': pending.current.key },
        body,
      });
      pending.current = null;
      setAccepted(run.dag_run_id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="o-card">
      <div className="o-hd">
        <h2>재학습 검토 필요</h2>
        <span className="o-tag live">연결됨</span>
      </div>
      <p>
        분포 변화가 조치 기준을 넘은 항목이 {data.action_fields.length}개 있습니다. 자동으로 재학습하지 않으며, 관리자가
        요청하면 확정 라벨이 충분한지 확인한 뒤 학습합니다.
      </p>
      {accepted ? (
        <p role="status">
          재학습 요청을 접수했습니다. <Link to="/admin/review">재학습 검토</Link>에서 진행 상태를 확인하세요. (실행 ID{' '}
          {accepted})
        </p>
      ) : (
        <>
          <label className="o-field">
            요청 사유
            <input value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
          </label>
          <button className="primary" disabled={busy || !reason.trim()} onClick={() => void submit()}>
            {busy ? '요청 중…' : '이 결과로 재학습 요청'}
          </button>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
