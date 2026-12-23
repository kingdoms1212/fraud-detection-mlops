import { Source } from '../../shared/ui/Source';
import { Tag } from '../../shared/ui/Tag';
import { type CurrentModel } from './LiveModelMetrics';

/** 운영 모델 카드: Registry champion과 실제 서빙 버전을 따로 표시 / Current model: registry champion vs serving version */
export function CurrentModelCard({ model }: { model?: CurrentModel }) {
  const serving = model?.serving;
  const mismatch = !!(model?.registry_version && serving && serving.version !== model.registry_version);
  return (
    <section className="o-card">
      <div className="o-hd">
        <h2>현재 운영 모델</h2>
        <Tag kind={serving || model?.registry_version ? 'live' : 'backend'} title="관리자 모델 조회 API" />
      </div>
      <dl className="o-dl">
        <dt>Registry 모델</dt>
        <dd>{model?.model_name ?? '미확인'}</dd>
        <dt>Registry champion</dt>
        <dd>{model?.registry_version ? `v${model.registry_version}` : '미확인'}</dd>
        <dt>실제 서빙 버전</dt>
        <dd>
          {serving ? `v${serving.version}` : '미확인'}
          {mismatch && <b className="o-warn-text"> · champion과 다름</b>}
        </dd>
        <dt>응답 인스턴스</dt>
        <dd>{serving?.instance ?? '미확인'}</dd>
        <dt>알고리즘 · 피처</dt>
        <dd>{serving ? `${serving.algorithm ?? '미확인'} · ${serving.feature_count}개` : '미확인'}</dd>
        <dt>학습일</dt>
        <dd>{serving?.trained_at ? serving.trained_at.slice(0, 10) : '미확인'}</dd>
        <dt>검증 AP</dt>
        <dd>
          {serving?.validation_ap == null
            ? '미확인'
            : `${serving.validation_ap.toFixed(3)}${serving.validation_period ? ` (${serving.validation_period}일차(거래일))` : ''}`}
        </dd>
      </dl>
      <Source>관리자 모델 조회 API · 서빙 정보는 이 요청에 응답한 인스턴스 기준</Source>
    </section>
  );
}
