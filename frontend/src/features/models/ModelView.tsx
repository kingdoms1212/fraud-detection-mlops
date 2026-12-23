import { Link, useSearchParams } from 'react-router-dom';
import { LiveComparison } from './LiveModelMetrics';
import { ModelEvidence } from './ModelEvidence';
import { ModelOverview, ModelViewProps } from './ModelOverview';

export function ModelView(p: ModelViewProps) {
  const [params] = useSearchParams();
  const evidence = params.get('view') === 'evidence';
  return (
    <>
      <div className="o-top">
        <div>
          <h1>모델 관리</h1>
          <p className="o-sub">운영 모델과 후보의 성능, 비용, 승인 결과를 비교합니다.</p>
        </div>
      </div>
      <div className="evidence-tabs" role="group" aria-label="모델 관리 화면">
        <Link to="/admin/models" aria-current={!evidence ? 'page' : undefined}>
          운영 현황
        </Link>
        <Link to="?view=evidence" aria-current={evidence ? 'page' : undefined}>
          선정 근거
        </Link>
      </div>
      {evidence ? (
        <>
          {p.run && <LiveComparison run={p.run} view="evidence" />}
          <ModelEvidence />
        </>
      ) : (
        <ModelOverview {...p} />
      )}
    </>
  );
}
