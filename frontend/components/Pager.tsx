const SIZES = [50, 100, 200, 500];

/** Page numbers to show: the first, the last and a few around the current one; null is a gap. */
function pageNumbers(current: number, last: number): (number | null)[] {
  const wanted = new Set([1, last, current - 2, current - 1, current, current + 1, current + 2]);
  const sorted = [...wanted].filter(n => n >= 1 && n <= last).sort((a, b) => a - b);
  const out: (number | null)[] = [];
  sorted.forEach((n, i) => { if (i && n - sorted[i - 1] > 1) out.push(null); out.push(n); });
  return out;
}

type PagerProps = { total: number; offset: number; size: number; onOffset: (o: number) => void; onSize: (s: number) => void };

export default function Pager({ total, offset, size, onOffset, onSize }: PagerProps) {
  const last = Math.max(1, Math.ceil(total / size));
  const current = Math.floor(offset / size) + 1;
  const go = (n: number) => onOffset((Math.min(Math.max(1, n), last) - 1) * size);
  const from = total ? offset + 1 : 0;
  const to = Math.min(offset + size, total);
  return (
    <div className="pager">
      <span className="range">{from}–{to} of {total}</span>
      <button disabled={current === 1} onClick={() => go(current - 1)}>Previous</button>
      {pageNumbers(current, last).map((n, i) => n === null
        ? <span key={`gap${i}`} className="gap">…</span>
        : <button key={n} className={n === current ? "current" : "plain"} aria-current={n === current ? "page" : undefined}
                  onClick={() => go(n)}>{n}</button>)}
      <button disabled={current === last} onClick={() => go(current + 1)}>Next</button>
      <label className="size">Rows
        <select value={size} onChange={e => onSize(Number(e.target.value))}>
          {SIZES.map(n => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>
    </div>
  );
}

