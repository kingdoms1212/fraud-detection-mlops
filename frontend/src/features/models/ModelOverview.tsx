import { useState } from 'react';
import { type Api } from '../../shared/api';
import { days, evaluation, type Evidence } from '../../shared/evaluation';
import { Source } from '../../shared/ui/Source';
import { Tag } from '../../shared/ui/Tag';
import { ConfusionCard } from '../performance/ModelErrors';
import { CurrentModelCard } from './CurrentModelCard';
import { LiveComparison, type CurrentModel, type RetrainingRun } from './LiveModelMetrics';
import { ModelCharts } from './ModelCharts';
import { useModelSwitch } from './ModelSwitch';

/** 모델 관리 (M04 시안을 앱으로) / Model management */
export type ModelViewProps = {
  username: string;
  api: Api;
  demo: boolean;
  model?: CurrentModel;
  run?: RetrainingRun;
  message: string;
};

export function ModelOverview({ username, api, demo, model, run, message }: ModelViewProps) {
  // [항목, v1, LightGBM 튜닝, XGBoost 튜닝, 낮을수록 좋음] · 시드 평균, 값은 backtestResults.ts의 evaluation
  const [v1m, lgm, xgm] = evaluation.evidence,
    TEST = days(evaluation.test.days);
  const metric = (
    label: string,
    get: (e: Evidence) => number,
    low: boolean,
    f: (v: number) => string,
    short: string,
  ): [string, number, number, number, boolean, (v: number) => string, string] => [
    label,
    get(v1m),
    get(lgm),
    get(xgm),
    low,
    f,
    short,
  ];
  const rows = [
    metric(
      `선택 구간 AP (${days(evaluation.selectionDays)}일차(거래일) · 후보 선정 기준)`,
      (e) => e.selectionAp ?? NaN,
      false,
      (v) => v.toFixed(3),
      'AP',
    ),
    metric(
      `테스트 AP (${TEST}일차(거래일))`,
      (e) => e.ap,
      false,
      (v) => v.toFixed(3),
      'AP',
    ),
    metric(
      '그냥 통과한 사기 (71점 미만)',
      (e) => e.missed,
      true,
      (v) => v.toLocaleString('en-US') + '건',
      '놓친 사기 건수',
    ),
    metric(
      '그냥 통과한 사기 금액',
      (e) => e.amount,
      true,
      (v) => '$' + v.toLocaleString('en-US'),
      '놓친 사기 금액',
    ),
    metric(
      '막힌 정상 결제 (81점 이상)',
      (e) => e.blocked,
      true,
      (v) => v + '건',
      '정상 차단',
    ),
    metric(
      '본인 확인 요청 (71~80점)',
      (e) => e.challenges,
      true,
      (v) => v + '건',
      '추가 인증',
    ),
    metric(
      '81점 이상 재현율',
      (e) => e.recall,
      false,
      (v) => v.toFixed(1) + '%',
      '재현율',
    ),
    metric(
      '81점 이상 정밀도',
      (e) => e.precision,
      false,
      (v) => v.toFixed(1) + '%',
      '정밀도',
    ),
  ];
  // 각 줄에서 두 후보 중 나은 쪽 · 표 아래 문장도 이 결과로 만듦 (숫자가 바뀌면 문장도 같이 바뀜)
  const winner = ([, , lg, xg, low]: (typeof rows)[number]) =>
    Number.isNaN(lg) || Number.isNaN(xg) || lg === xg
      ? ''
      : (low ? lg < xg : lg > xg)
        ? 'LightGBM 튜닝'
        : 'XGBoost 튜닝';
  const winsOf = (m: string) => [...new Set(rows.filter((r) => winner(r) === m).map((r) => r[6]))].join('·') || '없음';
  const [pick, setPick] = useState<'LightGBM 튜닝' | 'XGBoost 튜닝'>('LightGBM 튜닝');
  // 교체 조건 통과 문구: 재학습 실행 결과가 있으면 그 실행의 검사 결과, 없으면 고정 백테스트 / Gate text from the live run when available
  const runChecks = run?.result?.comparison?.candidates?.[pick.startsWith('LightGBM') ? 'lightgbm' : 'xgboost']?.checks;
  const pass = runChecks?.length
    ? `교체 조건 ${runChecks.length}가지 중 ${runChecks.filter((c) => c.passed).length}가지 통과 (Airflow Run ${run?.dag_run_id})`
    : '교체 조건 5가지 통과 (시드 3개 모두 · 고정 백테스트)';
  const sw = useModelSwitch({ api, demo, username, model, pick, pass });
  const bands = [
    ['0~50', '정상 진행', 'ok'],
    ['51~70', '위험 신호 (진행)', 'sig'],
    ['71~80', '추가 본인 확인 (이메일 6자리)', 'auth'],
    ['81~100', '즉시 차단', 'blk'],
  ];
  return (
    <>
      <div className="o-grid2">
        {!demo ? (
          <CurrentModelCard model={model} />
        ) : (
          <section className="o-card">
            <div className="o-hd">
              <h2>현재 운영 모델</h2>
              <Tag kind="example" />
            </div>
            <dl className="o-dl">
              <dt>이름</dt>
              <dd>fraud-model</dd>
              <dt>버전</dt>
              <dd>v1 · @champion</dd>
              <dt>알고리즘</dt>
              <dd>LightGBM · 피처 470개</dd>
              <dt>학습일</dt>
              <dd>2026-12-11</dd>
              <dt>검증 AP</dt>
              <dd>0.666 (102~130일차(거래일))</dd>
              <dt>전환 담당자</dt>
              <dd>
                <span className="o-who-chip">
                  <i>F</i>fraudops (관리자)
                </span>
              </dd>
              <dt>전환 사유</dt>
              <dd>첫 배포</dd>
            </dl>
            <Source>docs/evaluation/seo-data-model.md 머리 표</Source>
          </section>
        )}
        <section className="o-card">
          <div className="o-hd">
            <h2>점수 정책 · 고정 백테스트 기준</h2>
            <Tag kind="example" title="고정 백테스트 기준 · 현재 운영 정책과 다를 수 있음" />
          </div>
          <ul className="o-bands">
            {bands.map(([r, t, c]) => (
              <li key={r} className={c}>
                <b>{r}</b>
                {t}
              </li>
            ))}
          </ul>
          <p className="o-muted">고정 백테스트에 사용한 기준입니다. 현재 운영 정책은 서버 설정을 확인해 주세요.</p>
        </section>
      </div>
      {run ? (
        <LiveComparison run={run} />
      ) : (
        !demo && <p className="o-note">{message} · 아래는 고정 백테스트 자료입니다.</p>
      )}
      <ModelCharts tag={<Tag kind="example" />} />
      <ConfusionCard />
      <section className="o-card">
        <div className="o-hd">
          <h2>
            후보 모델 비교 · 같은 거래 {TEST}일차(거래일) {evaluation.test.total.toLocaleString('en-US')}건
          </h2>
          <Tag kind="example" />
        </div>
        <div className="o-table">
          <table className="o-cmp">
            <thead>
              <tr>
                <th>항목</th>
                <th>v1 (현재)</th>
                {(['LightGBM 튜닝', 'XGBoost 튜닝'] as const).map((m) => (
                  <th key={m} className={pick === m ? 'on' : ''}>
                    <label>
                      <input type="radio" name="cand" checked={pick === m} onChange={() => setPick(m)} />
                      {m}
                    </label>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(([k, v1, lg, xg, low, f]) => {
                const win = low ? Math.min(lg, xg) : Math.max(lg, xg);
                return (
                  <tr key={k}>
                    <td>{k}</td>
                    <td>{Number.isNaN(v1) ? '—' : f(v1)}</td>
                    {[
                      [lg, 'LightGBM 튜닝'],
                      [xg, 'XGBoost 튜닝'],
                    ].map(([v, m]) => (
                      <td
                        key={m as string}
                        className={(pick === m ? 'on ' : '') + (v === win && lg !== xg ? 'o-win' : '')}
                      >
                        {f(v as number)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="o-muted">
          굵은 초록 = 두 후보 중 나은 쪽. LightGBM은 {winsOf('LightGBM 튜닝')}에서, XGBoost는 {winsOf('XGBoost 튜닝')}
          에서 조금 앞섭니다. 팀은 선택 구간 AP({lgm.selectionAp?.toFixed(3)} &gt; {xgm.selectionAp?.toFixed(3)})로
          LightGBM을 1순위로 정했습니다. 추론 속도·메모리는 아직 측정 전입니다.
        </p>
        <div className="o-diff">
          <b>확인 중 · 결과가 서로 다름</b>
          <p>
            12/16 Airflow 재학습 검증(같은 평가 거래 {evaluation.test.total.toLocaleString('en-US')}건, 로컬 실행·깃
            반영 전)에서는 LightGBM은 교체 조건 5개를 통과했고, <b>XGBoost는 71점·81점 재현율 조건에 미달</b>했습니다.
            위 표(커밋된 백테스트 문서)에서는 둘 다 통과라서, ML 쪽 확인이 끝나면 이 표를 맞춥니다. 적용 검토 대상은
            양쪽 모두 LightGBM입니다.
          </p>
        </div>
        {sw.controls}
        <Source>docs/evaluation/02-retrain-model-evidence.md · 02-retrain-seed-results.md (시드 3개 평균)</Source>
      </section>
      {sw.history}
    </>
  );
}
