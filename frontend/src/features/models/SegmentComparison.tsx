export type Segment = {
  segment: string;
  value: string;
  rows: number;
  fraud: number;
  missed_fraud: number;
  blocked_normal: number;
};
type Change = { before: number; fixed: number; new: number; after: number };
export type CaseChanges = { missed_fraud: Change; blocked_normal: Change };
type Candidate = { label: string; segments?: Segment[]; changes?: CaseChanges };

const number = (value: number) => value.toLocaleString('ko-KR');
const signed = (value: number) => (value > 0 ? `+${number(value)}` : number(value));

/** 후보가 어떤 거래 묶음에서 나아지고 나빠졌는지, 기준 모델의 오판을 얼마나 고쳤는지 보여 준다 */
export function SegmentComparison({ reference, candidates }: { reference: Segment[]; candidates: Candidate[] }) {
  const shown = candidates.filter((candidate) => candidate.segments);
  const find = (candidate: Candidate, row: Segment) =>
    candidate.segments?.find((item) => item.segment === row.segment && item.value === row.value);
  return (
    <>
      <h3>기준 모델 오판의 변화</h3>
      <div className="o-table">
        <table>
          <thead>
            <tr>
              <th scope="col">모델</th>
              <th scope="col">놓친 사기 · 고침 / 새로 생김</th>
              <th scope="col">잘못 막은 정상 · 고침 / 새로 생김</th>
            </tr>
          </thead>
          <tbody>
            {shown.map(({ label, changes }) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {[changes?.missed_fraud, changes?.blocked_normal].map((change, index) => (
                  <td key={index}>
                    {change
                      ? `${number(change.before)} → ${number(change.after)}건 · ${number(change.fixed)} / ${number(change.new)}`
                      : '—'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>거래 묶음별 놓친 사기</h3>
      <div className="o-table">
        <table>
          <thead>
            <tr>
              <th scope="col">묶음</th>
              <th scope="col">평가 / 사기</th>
              <th scope="col">기준 모델</th>
              {shown.map(({ label }) => (
                <th scope="col" key={label}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {reference.map((row) => (
              <tr key={`${row.segment}/${row.value}`}>
                <th scope="row">
                  {row.segment} · {row.value}
                </th>
                <td>
                  {number(row.rows)} / {number(row.fraud)}
                </td>
                <td>{number(row.missed_fraud)}</td>
                {shown.map((candidate) => {
                  const item = find(candidate, row);
                  return (
                    <td key={candidate.label}>
                      {item ? `${number(item.missed_fraud)} (${signed(item.missed_fraud - row.missed_fraud)})` : '—'}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="o-muted">승인 판정에는 전체 지표만 씁니다. 특정 묶음에서 놓친 사기가 늘면 등록 전에 확인하세요.</p>
    </>
  );
}
