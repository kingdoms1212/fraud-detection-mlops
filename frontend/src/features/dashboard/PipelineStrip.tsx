import { useEffect, useState } from 'react';
import { type Api } from '../../shared/api';
import { Tag } from '../../shared/ui/Tag';
import { driftMetric, useDriftReport } from '../drift/DriftMonitor';
import { SystemStatus, fmtAgo } from '../system/systemStatus';
import { metricFor, stages, type Metric, type Stage } from '../../shared/pipeline';

/** ML 단계 상태 줄: 데이터 → 모델 → 기록 → 서빙 → 감시 → 재학습 → 배포 / ML pipeline status strip */
const defaultFeed = '/pipeline.json';
const feed = import.meta.env.VITE_PIPELINE_URL?.trim() || defaultFeed;
const seconds = Number(import.meta.env.VITE_PIPELINE_REFRESH_SECONDS);
const interval = Number.isInteger(seconds) && seconds >= 5 && seconds <= 3600 ? seconds : 30;

export function PipelineStrip({ status, demo, api }: { status: SystemStatus; demo: boolean; api: Api }) {
  const drift = driftMetric(useDriftReport(api, !demo));
  const url = demo ? defaultFeed : feed;
  const [result, setResult] = useState<{ url: string; data: unknown; at: number; failed: boolean }>();
  const [refresh, reload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const endpoint = new URL(url, location.origin);
        if (endpoint.origin !== location.origin) throw Error('Invalid feed origin');
        const response = await fetch(endpoint, {
          cache: 'no-store',
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]),
        });
        if (!response.ok) throw Error('Unavailable');
        const data: unknown = await response.json();
        if (!data || typeof data !== 'object' || Array.isArray(data)) throw Error('Invalid feed');
        if (!controller.signal.aborted) setResult({ url, data, at: Date.now(), failed: false });
      } catch {
        if (!controller.signal.aborted) setResult({ url, data: null, at: Date.now(), failed: true });
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(update, interval * 1000);
      }
    }
    void update();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [url, refresh]);
  const current = result?.url === url ? result : undefined;
  const server = status.checks.find((check) => check.key === 'server');
  const connected = server?.state === 'ok' || server?.state === 'warn';
  const serving: Metric = {
    tool: 'FastAPI',
    state: server?.state ?? 'idle',
    source: demo ? '샘플 모드에서 조회하지 않음' : (server?.api ?? '확인 전'),
    kind: demo ? 'example' : connected ? 'live' : 'unknown',
    value: demo ? '샘플 모드' : (server?.value ?? '확인 중'),
    note: demo
      ? '서버 조회 안 함'
      : server?.ms != null
        ? server.ms + 'ms · ' + fmtAgo(status.checkedAt)
        : fmtAgo(status.checkedAt),
  };
  const cards = (Object.keys(stages) as Stage[]).map((id) => {
    const item: Metric =
      id === 'serving'
        ? serving
        : id === 'monitor' && drift
          ? drift
          : current?.data
            ? metricFor(id, current.data, !demo && url !== defaultFeed)
            : {
                kind: 'unknown',
                state: 'idle',
                tool: '—',
                value: current ? '조회 실패' : '확인 중',
                note: '',
                source: '조회 전 또는 응답 없음',
              };
    return { ...item, id, name: stages[id] };
  });
  return (
    <section className="o-card o-pipe">
      <div className="o-hd">
        <h2>모델 운영 단계</h2>
        <small>
          {current?.failed
            ? '자료 조회 실패 · 자동 재시도'
            : current
              ? '자료 조회 ' + new Date(current.at).toLocaleTimeString('ko-KR')
              : '자료 조회 중'}{' '}
          · {interval}초 간격
          <button className="pipe-refresh" onClick={() => reload((r) => r + 1)}>
            자료 갱신
          </button>
        </small>
      </div>
      <ol>
        {cards.map((s) => (
          <li key={s.id} className={s.state}>
            <div className="o-pipe-top">
              <span className="o-dot" />
              <b>{s.name}</b>
              {s.kind === 'pending' || s.kind === 'unknown' ? (
                <span className="o-tag backend">{s.kind === 'pending' ? '미연동' : '미확인'}</span>
              ) : (
                <Tag kind={s.kind} title={s.source} />
              )}
            </div>
            <small>{s.tool}</small>
            <strong>{s.value}</strong>
            <em>{s.note}</em>
          </li>
        ))}
      </ol>
      <details className="o-source">
        <summary>단계별 출처와 근거</summary>
        {cards.map((s) => (
          <div key={s.id}>
            <b>{s.name}</b>　{s.source}
          </div>
        ))}
      </details>
    </section>
  );
}
