import { labels } from '../format';

export function Badge({ status }: { status: string }) {
  return (
    <span className={'badge ' + status.toLowerCase()}>
      <i />
      {labels[status] || status}
    </span>
  );
}
