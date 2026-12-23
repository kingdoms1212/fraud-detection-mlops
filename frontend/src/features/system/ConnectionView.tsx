import { RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { Tag, TagKind } from '../../shared/ui/Tag';
import { DRIFT_PATH } from '../drift/DriftMonitor';
import { PENDING_DEFS, STATE_TEXT, SystemStatus, counts, fmtAgo, fmtDur } from './systemStatus';

/** 시스템 상태 페이지 / System status page (기존 연결 점검 자리) */
export function ConnectionView({ status }: { status: SystemStatus }) {
  const [showApi, setShowApi] = useState(false);
  const c = counts(status.checks);
  const screens: [string, string, TagKind, string][] = [
    ['대시보드 숫자 카드', 'GET /admin/dashboard', 'live', ''],
    ['거래 내역 · 상세', 'GET /admin/transactions, /admin/transactions/{id}', 'live', ''],
    ['고위험 알림 · 읽음', 'GET /admin/alerts, POST /admin/alerts/{id}/read', 'live', ''],
    ['재학습 검토 대상', 'GET /admin/transactions?review_only=true', 'live', ''],
    [
      '모의 결제 · 이메일 인증',
      'POST /transactions, /email/send·verify·retry',
      'live',
      '결제 테스트 키는 개발 서버가 붙임',
    ],
    ['재학습 요청', 'GET · POST /admin/retraining/requests', 'live', '백엔드에 Airflow 연결 설정 필요'],
    [
      '모델 전환 · 복구 (담당자 기록)',
      'GET · POST /admin/models/transitions',
      'live',
      '전환 작업자를 켠 환경에서 요청 가능',
    ],
    ['점수 기준', 'GET · POST /admin/policy', 'live', ''],
    ['후보 등록 승인', 'POST /admin/retraining/requests/{key}/registration', 'live', '백엔드에 Airflow 연결 설정 필요'],
    ['모델 성능 · 후보 비교', '없음', 'example', 'MLflow 조회 API 생기면 교체'],
    ['드리프트 감시', `GET ${DRIFT_PATH}`, 'live', '감시 DAG 실행 결과 필요'],
    ['비밀번호 변경', '없음', 'backend', 'E03 · 화면은 준비됨'],
  ];
  const dot = (k: string) => {
    const x = status.checks.find((y) => y.key === k);
    return x ? x.state : 'idle';
  };
  const flow: [string, string][] = [
    ['결제 요청', 'server'],
    ['결제 서버 (FastAPI)', 'server'],
    ['위험 점수 (모델)', 'model'],
    ['DB (MySQL)', 'db'],
    ['관리자 화면', 'data'],
  ];
  return (
    <div className={showApi ? 'o-sys api-on' : 'o-sys'}>
      <div className="o-top">
        <div>
          <h1>시스템 상태</h1>
          <p className="o-sub">
            결제가 들어와서 판정·저장·관리자 화면까지 가는 각 단계가 정상인지 봅니다. 30초마다 새로 고칩니다 ·{' '}
            {fmtAgo(status.checkedAt)}.
          </p>
        </div>
        <div className="o-sys-tools">
          <span className="o-sys-cnt">
            <b className="ok">정상 {c.ok}</b>
            <b className="warn">주의 {c.warn}</b>
            <b className="down">중단 {c.down}</b>
            <b className="idle">연결 전 {PENDING_DEFS.length}</b>
          </span>
          <label className="o-switch">
            <input type="checkbox" checked={showApi} onChange={(e) => setShowApi(e.target.checked)} />
            <i />
            API 보기
          </label>
          <button className="secondary" disabled={status.busy} onClick={() => void status.run()}>
            <RefreshCw size={15} />
            다시 확인
          </button>
        </div>
      </div>
      <div className="o-flow">
        {flow.map(([n, k], i) => (
          <span key={n}>
            {i > 0 && <em>→</em>}
            <span className="o-flow-i">
              <b className={dot(k)} />
              {n}
            </span>
          </span>
        ))}
        <em>·</em>
        <span className="o-flow-i">
          <b className="idle" />
          MLflow · Airflow · Evidently <small>(연결 전)</small>
        </span>
      </div>
      <div className="o-cards">
        {status.checks.map((x) => (
          <div key={x.key} className={'o-sc ' + x.state}>
            <div className="o-sc-hd">
              <b>{x.name}</b>
              <span className={'o-st ' + x.state}>{STATE_TEXT[x.state]}</span>
            </div>
            <small>{x.desc}</small>
            <strong>{x.value}</strong>
            <code className="o-api">{x.api}</code>
            <span className="o-meta">
              {x.ms != null ? `응답 ${x.ms}ms · ` : ''}
              {x.state === 'down' && x.downSince
                ? `${fmtDur(Date.now() - x.downSince)}째 중단`
                : fmtAgo(status.checkedAt)}
            </span>
          </div>
        ))}
        {PENDING_DEFS.map((x) => (
          <div key={x.key} className="o-sc idle">
            <div className="o-sc-hd">
              <b>{x.name}</b>
              <span className="o-st idle">○ 연결 전</span>
            </div>
            <small>{x.desc}</small>
            <strong>{x.value}</strong>
            <code className="o-api">없음</code>
            <span className="o-meta">
              <Tag kind="backend" />
            </span>
          </div>
        ))}
      </div>
      <section className="o-card">
        <div className="o-hd">
          <h2>화면별 연결 상태</h2>
          <small>회의에서 "왜 안 돼요?"가 나오면 이 표를 보세요</small>
        </div>
        <div className="o-table">
          <table>
            <thead>
              <tr>
                <th>화면</th>
                <th className="o-apicol">API</th>
                <th>상태</th>
                <th>필요한 것</th>
              </tr>
            </thead>
            <tbody>
              {screens.map((s) => (
                <tr key={s[0]}>
                  <td>{s[0]}</td>
                  <td className={'o-apicol ' + (s[1] === '없음' ? 'o-muted' : 'mono')}>{s[1]}</td>
                  <td>
                    <Tag kind={s[2]} />
                  </td>
                  <td className="o-muted">{s[3] || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
