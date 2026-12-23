import { RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Page, Transaction, type Api } from '../../shared/api';
import { Heading } from '../../shared/ui/Heading';
import { LISTS, type ListKind, type ReviewSelection } from './review';
import { TransactionTable } from './TransactionTable';

const REVIEW_LISTS: ListKind[] = ['pattern', 'missed', 'blocked'];
const ALL_LISTS: ListKind[] = ['all', 'pattern'];

export function Transactions({
  demo,
  api,
  samples,
  compact = false,
  reviewMode = false,
  selection,
}: {
  demo: boolean;
  api: Api;
  samples: Transaction[];
  compact?: boolean;
  reviewMode?: boolean;
  selection?: ReviewSelection;
}) {
  const [items, setItems] = useState<Transaction[]>([]),
    [next, setNext] = useState<number | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [kind, setKind] = useState<ListKind>(reviewMode ? 'pattern' : 'all');
  const query = LISTS[kind].query;
  const load = useCallback(
    async (before?: number) => {
      setBusy(true);
      setError('');
      if (!before) setItems([]);
      try {
        const result = await api<Page<Transaction>>(
          `/admin/transactions?limit=25${before ? `&before_id=${before}` : ''}${query}`,
        );
        setItems((old) =>
          before ? [...new Map([...old, ...result.items].map((t) => [t.transaction_id, t])).values()] : result.items,
        );
        setNext(result.next_before_id);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [api, query],
  );
  useEffect(() => {
    if (!demo) void load();
  }, [demo, load]);
  // 20초마다 첫 페이지만 조용히 다시 읽음. '더 보기'로 이전 거래를 펼쳤으면 읽던 자리를 지키려고 멈춤
  // Quietly refresh page 1 every 20 s; paused once older pages are loaded so the list doesn't jump
  const [polled, setPolled] = useState<Date | null>(null);
  useEffect(() => {
    if (demo || items.length > 25) return;
    const t = setInterval(async () => {
      try {
        const r = await api<Page<Transaction>>(`/admin/transactions?limit=25${query}`);
        setItems(r.items);
        setNext(r.next_before_id);
        setPolled(new Date());
      } catch {
        /* 다음 주기에 다시 시도 */
      }
    }, 20000);
    return () => clearInterval(t);
  }, [demo, api, query, items.length]);
  return (
    <>
      {!compact && (
        <Heading
          title={reviewMode ? '재학습 검토' : '거래 내역'}
          subtitle={
            (reviewMode
              ? '처음 보는 값이 들어온 거래와 판정이 틀린 거래를 확인하고 재학습 대상으로 고릅니다.'
              : '서버의 최신 거래 판정과 인증 상태를 확인하세요.') +
            (demo
              ? ''
              : items.length > 25
                ? ' · 이전 거래를 펼쳐서 자동 갱신 멈춤'
                : ` · 20초마다 자동 갱신${polled ? ` (마지막 ${polled.toLocaleTimeString('ko-KR')})` : ''}`)
          }
        >
          <button className="secondary" disabled={busy} onClick={() => (demo ? undefined : load())}>
            <RefreshCw size={15} />
            새로고침
          </button>
        </Heading>
      )}
      {!compact && !demo && (
        <div className="tabs">
          {(reviewMode ? REVIEW_LISTS : ALL_LISTS).map((name) => (
            <button key={name} className={kind === name ? 'active' : ''} onClick={() => setKind(name)}>
              {LISTS[name].label}
            </button>
          ))}
          <small>{LISTS[kind].note}</small>
        </div>
      )}
      {error && (
        <div className="error">
          {error}
          <button onClick={() => load()}>재시도</button>
        </div>
      )}
      {busy && !items.length ? (
        <div className="empty">거래 불러오는 중…</div>
      ) : (
        <div className={compact ? '' : 'panel'}>
          <TransactionTable items={demo ? samples : items} review={kind !== 'all' && !demo} selection={selection} />
        </div>
      )}
      {next !== null && !demo && (
        <button className="secondary load-more" disabled={busy} onClick={() => load(next)}>
          다음 거래 불러오기
        </button>
      )}
    </>
  );
}
