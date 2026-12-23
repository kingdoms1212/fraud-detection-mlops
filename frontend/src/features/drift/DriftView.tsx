import { type Api } from '../../shared/api';
import { driftBacktest } from '../../shared/evaluation';
import { Source } from '../../shared/ui/Source';
import { Tag } from '../../shared/ui/Tag';
import { DriftRetraining } from './DriftRetraining';
import { DriftMonitorCard, useDriftReport } from './DriftMonitor';

/** 드리프트 (재현율 하락) / Drift view */
export function DriftView({ demo, api }: { demo: boolean; api: Api }) {
  const drift = useDriftReport(api, !demo);
  const periods = [
    { name: 'valid', days: '102~130일차(거래일)', recall: 46.9, precision: 89.8 },
    { name: 'sim', days: '131~161일차(거래일)', recall: 35.1, precision: 81.8 },
    { name: 'final', days: '162~182일차(거래일)', recall: 36.9, precision: 82.7 },
  ];
  const split = [
    ['train', '1~101', '356,216', '3.38%', '학습'],
    ['valid', '102~130', '88,957', '4.04%', '모델 선택'],
    ['sim', '131~161', '86,636', '3.26%', '운영 시뮬레이션'],
    ['final', '162~182', '58,731', '3.76%', '최종 테스트'],
  ];
  return (
    <>
      <div className="o-top">
        <div>
          <h1>드리프트</h1>
          <p className="o-sub">시간이 지나며 모델이 잡는 사기가 줄어드는지 봅니다. 줄어들면 재학습 근거가 됩니다.</p>
        </div>
      </div>
      <DriftMonitorCard demo={demo} state={drift} />
      <DriftRetraining api={api} state={drift} />
      <section className="o-card">
        <div className="o-hd">
          <h2>81점 기준 재현율 · 정밀도 (v1)</h2>
          <Tag kind="example" />
        </div>
        <div className="o-bars">
          {periods.map((p) => (
            <div key={p.name} className="o-bar">
              <small>
                {p.name} · {p.days}
              </small>
              <div className="o-bar-row">
                <span>재현율</span>
                <i style={{ width: p.recall + '%' }} className="r" />
                <b>{p.recall}%</b>
              </div>
              <div className="o-bar-row">
                <span>정밀도</span>
                <i style={{ width: p.precision + '%' }} className="p" />
                <b>{p.precision}%</b>
              </div>
            </div>
          ))}
        </div>
        <p className="o-note">
          재현율 46.9% → 36.9%: 시간이 지나며 놓치는 사기가 늘었습니다. v1 학습 때 정한 임계값 0.185도 이 기간엔 재현율
          58%밖에 안 됩니다.
        </p>
        <Source>docs/evaluation/seo-data-model.md §2, §3-3-1</Source>
      </section>
      <section className="o-card">
        <div className="o-hd">
          <h2>데이터 구간 (시간순)</h2>
          <Tag kind="example" />
        </div>
        <div className="o-table">
          <table>
            <thead>
              <tr>
                <th>구간</th>
                <th>일차</th>
                <th>건수</th>
                <th>사기율</th>
                <th>용도</th>
              </tr>
            </thead>
            <tbody>
              {split.map((r) => (
                <tr key={r[0]}>
                  {r.map((c, i) => (
                    <td key={i}>{c}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Source>docs/evaluation/seo-data-model.md §1-2</Source>
      </section>
      <section className="o-card">
        <div className="o-hd">
          <h2>주간 분포 변화 · 라벨 전 지표 (v1 고정 백테스트)</h2>
          <Tag kind="example" title="고정 백테스트 · 운영 DB 아님" />
        </div>
        <p className="o-muted">
          기준 {driftBacktest.baselineDays[0]}~{driftBacktest.baselineDays[1]}일차(거래일){' '}
          {driftBacktest.baselineRows.toLocaleString('en-US')}건과 7일 단위로 비교 · 같은 v1 점수라 모델 교체 영향 없이
          기간 변화만 봅니다 · 경보 임계값 {driftBacktest.alertThreshold ?? '미설정'}
        </p>
        <div className="o-table">
          <table>
            <thead>
              <tr>
                <th>기간</th>
                <th>거래 수</th>
                <th>거래 금액 PSI</th>
                <th>v1 점수 PSI</th>
              </tr>
            </thead>
            <tbody>
              {driftBacktest.windows.map((w) => (
                <tr key={w.days[0]}>
                  <td>
                    {w.days[0]}~{w.days[1]}일차
                  </td>
                  <td>{w.rows.toLocaleString('en-US')}</td>
                  <td>{w.amountPsi == null ? '제외 (3일 구간)' : w.amountPsi.toFixed(4)}</td>
                  <td>{w.scorePsi == null ? '제외 (3일 구간)' : w.scorePsi.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="o-note">
          7일 구간 PSI가 모두 0.012 이하로, 이 기간 입력·점수 분포는 거의 그대로입니다. 그런데도 아래 재현율은 검증
          구간보다 낮습니다. 분포만 보면 놓치는 성능 저하가 있어서, 라벨이 확정된 뒤의 재현율을 따로 봅니다.
        </p>
        <Source>docs/evaluation/kyeongho-challenger-monitoring/drift-backtest.json (신경호, 487d1e4)</Source>
      </section>
      <section className="o-card">
        <div className="o-hd">
          <h2>주간 재현율 · 라벨 확정 후 지표 (v1 고정 백테스트)</h2>
          <Tag kind="example" title="IEEE-CIS 역사 라벨 · 운영 DB 아님" />
        </div>
        <div className="o-table">
          <table>
            <thead>
              <tr>
                <th>기간</th>
                <th>거래 수</th>
                <th>실제 사기</th>
                <th>71점 이상 재현율</th>
                <th>81점 이상 재현율</th>
              </tr>
            </thead>
            <tbody>
              {driftBacktest.windows
                .filter((w) => w.recall81 != null)
                .map((w) => (
                  <tr key={w.days[0]}>
                    <td>
                      {w.days[0]}~{w.days[1]}일차
                    </td>
                    <td>{w.rows.toLocaleString('en-US')}</td>
                    <td>{w.fraud?.toLocaleString('en-US')}</td>
                    <td>{w.recall71}%</td>
                    <td>{w.recall81}%</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        <Source>같은 파일 · 162~182일차 저장된 v1 점수와 역사 라벨 연결</Source>
      </section>
    </>
  );
}
