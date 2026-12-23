import { Check, RotateCw, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { Alert, Transaction, type Api } from '../../shared/api';
import { dateTime, labels, score } from '../../shared/format';
import { sampleSources } from '../../shared/sampleData';
import { Badge } from '../../shared/ui/Badge';
import { Heading } from '../../shared/ui/Heading';
import { canRejudge, labelText, reviewReason } from './review';

export function Detail({
  demo,
  api,
  samples,
  alerts,
  read,
}: {
  demo: boolean;
  api: Api;
  samples: Transaction[];
  alerts: Alert[];
  read: (id: number) => Promise<void>;
}) {
  const fromReview = (useLocation().state as { from?: string } | null)?.from === 'review';
  const { id } = useParams();
  const [t, setT] = useState<Transaction | null>(null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    setT(null);
    setError('');
    if (demo) {
      const found = samples.find((t) => String(t.transaction_id) === id);
      setT(found || null);
      if (!found) setError('거래를 찾을 수 없습니다.');
    } else
      api<Transaction>(`/admin/transactions/${id}?include_review=true`)
        .then((t) => {
          if (active) setT(t);
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [id, demo, api, samples]);
  async function rejudge() {
    setBusy(true);
    setError('');
    try {
      const result = await api<Transaction>(`/admin/transactions/${id}/rejudge`, { method: 'POST' });
      setT((old) => old && { ...old, ...result });
      if (result.status === 'HELD' && result.reason === t?.reason)
        setError('아직 점수를 낼 수 없습니다. 잠시 후 다시 시도해 주세요.');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Link className="text-link" to={fromReview ? '/admin/review' : '/admin/transactions'}>
        {fromReview ? '← 재학습 검토' : '← 거래 목록'}
      </Link>
      <Heading title={`거래 #${id}`} subtitle="최신 거래 판정과 최근 인증 정보를 확인하세요." />
      {error && <div className="error">{error}</div>}
      {t ? (
        <div className="detail-grid">
          <section className="panel detail">
            <div className="panel-title">
              <h2>거래 판정</h2>
              <Badge status={t.status} />
            </div>
            <div className="big-score">
              {score(t.risk_score)}
              <small>{t.risk_score !== null && '/ 100'}</small>
            </div>
            <dl>
              {[
                ['거래 ID', `#${t.transaction_id}`],
                ['판정 사유', `${labels[t.reason] || t.reason} (${t.reason})`],
                ['모델 버전', t.model_version ?? '버전 미확인'],
                ['정책 버전', t.policy_version ?? '버전 미확인'],
                ['금액 · 생성 시각', '현재 관리자 API에서 미제공'],
                ...(demo && sampleSources[t.transaction_id]
                  ? [['샘플 출처', 'ml/serving/examples/' + sampleSources[t.transaction_id]]]
                  : []),
              ].map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            {!demo && canRejudge(t) && (
              <>
                <p className="muted">
                  모델 점수를 못 내 보류된 거래입니다. 다시 판정해 추가 인증 구간이 나오면 고객이 직접 인증해야 합니다.
                </p>
                <button className="primary" disabled={busy} onClick={() => void rejudge()}>
                  <RotateCw size={15} />
                  {busy ? '판정 중…' : '다시 판정'}
                </button>
              </>
            )}
          </section>
          <section className="panel detail">
            <div className="panel-title">
              <h2>최근 인증</h2>
              <ShieldCheck size={19} />
            </div>
            {t.authentication ? (
              <dl>
                {[
                  ['인증 방식', t.authentication.method],
                  ['인증 상태', t.authentication.status],
                  ['시도 번호', t.authentication.attempt],
                  ['만료 시각', dateTime(t.authentication.expires_at)],
                ].map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <div className="empty">이 거래에는 인증 정보가 없습니다.</div>
            )}
            <div className="notice">전체 판정·인증 이력은 API 제공 후 연결됩니다.</div>
          </section>
          {!demo && (
            <section className="panel detail">
              <div className="panel-title">
                <h2>새 패턴 검토</h2>
                <span className="subtle-tag">결제 판정과 별도</span>
              </div>
              <dl>
                {[
                  [
                    '검토 이유',
                    (t.review_reasons || []).length
                      ? (t.review_reasons || []).map(reviewReason).join(', ')
                      : '검토 대상 아님',
                  ],
                  ['확정 여부', labelText(t)],
                  ['감지 시각', dateTime(t.review_detected_at ?? null)],
                  ['검토 모델 버전', t.review_model_version ?? '—'],
                  ['확정 시각', dateTime(t.labeled_at ?? null)],
                ].map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
          <section className="panel detail">
            <h2>연결된 알림</h2>
            {alerts
              .filter((a) => a.transaction_id === t.transaction_id)
              .map((a) => (
                <div className="linked-alert" key={a.alert_id}>
                  <p>
                    알림 #{a.alert_id} · 읽음 {dateTime(a.read_at)}
                  </p>
                  <button
                    className="secondary"
                    disabled={busy || !!a.read_at}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await read(a.alert_id);
                      } catch (e) {
                        setError((e as Error).message);
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    <Check size={15} />
                    {a.read_at ? '읽음 완료' : '읽음 처리'}
                  </button>
                </div>
              ))}
            {!alerts.some((a) => a.transaction_id === t.transaction_id) && (
              <p className="muted">현재 조회된 연결 알림이 없습니다.</p>
            )}
          </section>
        </div>
      ) : (
        !error && <div className="empty">거래 조회 중…</div>
      )}
    </>
  );
}
