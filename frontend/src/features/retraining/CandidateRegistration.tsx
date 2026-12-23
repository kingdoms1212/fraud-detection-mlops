import { useState } from 'react';
import type { Api } from '../../shared/api';
import { RETRAINING_REQUESTS, type RetrainingRun } from '../models/LiveModelMetrics';

const BLOCKED: Record<string, string> = {
  score_policy_changed: '비교한 뒤 점수 기준이 바뀌어 등록하지 않았습니다. 재학습을 다시 요청해 주세요.',
  champion_changed: '비교한 뒤 운영 모델이 바뀌어 등록하지 않았습니다. 재학습을 다시 요청해 주세요.',
};

/** 등록 상태를 한 문장으로. 승인 버튼을 보여야 하면 빈 문자열 */
export function registrationText({ state, result }: NonNullable<RetrainingRun['registration']>): string {
  if (state === 'queued' || state === 'running') return '후보를 등록하고 있습니다. 결과 보기를 다시 누르면 갱신됩니다.';
  if (state !== 'success') return '';
  if (result?.state === 'registered')
    return `후보 v${result.model_version}(@challenger)로 등록했습니다. 운영 모델 교체는 모델 관리 화면에서 요청합니다.`;
  return BLOCKED[result?.reason ?? ''] ?? '등록 결과를 확인하지 못했습니다.';
}

/** 비교를 통과한 추천 후보를 관리자가 승인해 후보 모델로 등록한다 */
export function CandidateRegistration({ api, run, onChange }: { api: Api; run: RetrainingRun; onChange: () => void }) {
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!run.registration) return null;
  const text = registrationText(run.registration);

  async function approve() {
    setBusy(true);
    setError('');
    try {
      await api(`${RETRAINING_REQUESTS}/${run.key}/registration`, {
        method: 'POST',
        body: JSON.stringify({ reason: reason.trim() }),
      });
      onChange();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="notice">
      <p>
        <b>후보 등록</b>
      </p>
      {text ? (
        <p>{text}</p>
      ) : (
        <>
          <p>
            {run.registration.state === 'failed' && '이전 등록이 실패했습니다. '}
            비교 결과를 확인했으면 추천 후보({run.result?.recommended_candidate})를 등록할 수 있습니다. 운영 모델은
            바뀌지 않습니다.
          </p>
          <label className="o-field">
            승인 사유
            <input value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
          </label>
          <button type="button" className="primary" disabled={busy || !reason.trim()} onClick={() => void approve()}>
            {busy ? '요청 중…' : '후보로 등록'}
          </button>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
