/** A small spinning ring with an optional label. */
export default function Spinner({ label }: { label?: string }) {
  return (
    <span className="spinner" role="status" aria-live="polite">
      <span className="ring" aria-hidden />
      {label && <span>{label}</span>}
    </span>
  );
}
