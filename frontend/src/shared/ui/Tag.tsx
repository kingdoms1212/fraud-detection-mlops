export type TagKind = 'live' | 'example' | 'backend' | 'backtest' | 'sim' | 'assume';
const TAG_TEXT: Record<TagKind, string> = {
  live: '연결됨',
  example: '예시',
  backend: '미연동',
  backtest: '백테스트',
  sim: '시뮬레이션',
  assume: '비용 가정',
};

/** 데이터 출처 딱지 / Data source tag */
export function Tag({ kind, title }: { kind: TagKind; title?: string }) {
  return (
    <span className={'o-tag ' + kind} title={title}>
      {TAG_TEXT[kind]}
    </span>
  );
}
