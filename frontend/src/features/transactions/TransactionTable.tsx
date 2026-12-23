import { ChevronRight } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Transaction } from '../../shared/api';
import { labels, score } from '../../shared/format';
import { Badge } from '../../shared/ui/Badge';
import type { ReviewSelection } from './review';
import { labelText, reviewReason } from './review';

export function TransactionTable({
  items,
  review = false,
  selection,
}: {
  items: Transaction[];
  review?: boolean;
  selection?: ReviewSelection;
}) {
  const navigate = useNavigate(),
    here = useLocation().pathname;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {selection && <th scope="col">선택</th>}
            <th>거래 ID</th>
            <th>위험 점수</th>
            <th>대응 상태</th>
            <th>판정 사유</th>
            {review && (
              <>
                <th>검토 이유</th>
                <th>확정 여부</th>
              </>
            )}
            <th>모델 / 정책</th>
            <th>인증 상태</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {items.map((t) => (
            <tr
              key={t.transaction_id}
              className="row-link"
              onClick={(e) => {
                if (!(e.target as HTMLElement).closest('a, input'))
                  navigate(`/admin/transactions/${t.transaction_id}`, {
                    state: { from: here === '/admin/review' ? 'review' : 'transactions' },
                  });
              }}
            >
              {selection && (
                <td>
                  <input
                    type="checkbox"
                    aria-label={`거래 ${t.transaction_id} 선택`}
                    checked={selection.ids.includes(t.transaction_id)}
                    disabled={
                      !selection.ids.includes(t.transaction_id) &&
                      (t.label_status !== 'confirmed' || selection.ids.length >= 100)
                    }
                    onChange={() => selection.toggle(t.transaction_id)}
                  />
                </td>
              )}
              <td>
                <Link className="transaction-id" to={`/admin/transactions/${t.transaction_id}`}>
                  #{t.transaction_id}
                </Link>
              </td>
              <td>
                <div className="score">
                  <b>{score(t.risk_score)}</b>
                  {t.risk_score !== null && (
                    <span>
                      <i
                        style={{
                          width: `${Math.min(100, Math.max(0, t.risk_score))}%`,
                          background:
                            t.status === 'BLOCKED' ? '#e16c77' : t.status === 'AUTH_REQUIRED' ? '#e9ad4d' : '#4479f2',
                        }}
                      />
                    </span>
                  )}
                </div>
              </td>
              <td>
                <Badge status={t.status} />
              </td>
              <td>{labels[t.reason] || t.reason}</td>
              {review && (
                <>
                  <td>{(t.review_reasons || []).map(reviewReason).join(', ') || '—'}</td>
                  <td>{labelText(t)}</td>
                </>
              )}
              <td className="mono">
                {t.model_version === null ? '버전 미확인' : `v${t.model_version}`}{' '}
                <span className="muted">/ {t.policy_version || '버전 미확인'}</span>
              </td>
              <td>{t.authentication ? `${t.authentication.method} · ${t.authentication.status}` : '해당 없음'}</td>
              <td>
                <Link aria-label={`거래 ${t.transaction_id} 상세`} to={`/admin/transactions/${t.transaction_id}`}>
                  <ChevronRight size={16} />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {items.length === 0 && (
        <div className="empty">
          {review ? (
            <>
              처음 보는 값(새 브라우저·기기·카드 그룹 등)이 들어온 거래가 아직 없습니다.
              <br />
              과거 거래 재생으로 거래를 보내면, 학습 때 없던 값이 들어온 거래가 여기 쌓입니다.
            </>
          ) : (
            <>
              아직 들어온 거래가 없습니다.
              <br />
              과거 거래 재생에서 "결제 API로 보내기"를 누르거나 모의 결제를 하면 채워집니다.
            </>
          )}
        </div>
      )}
    </div>
  );
}
