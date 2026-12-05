/** The app mark: a 9:16 frame with one red line, the part that goes in the short.
 *  Drawn as in docs/brand (27 × 48 grid: frame 4 thick, line 15 × 4.5 at 65% of the height). */
export function Mark({ size = 22 }: { size?: number }) {
  return (
    <svg width={(size * 27) / 48} height={size} viewBox="0 0 27 48" fill="none" aria-hidden="true">
      <path fillRule="evenodd" fill="currentColor"
        d="M5 0h17a5 5 0 0 1 5 5v38a5 5 0 0 1-5 5H5a5 5 0 0 1-5-5V5a5 5 0 0 1 5-5zM5 4h17a1 1 0 0 1 1 1v38a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z" />
      <rect x="6" y="29" width="15" height="4.5" fill="var(--red)" />
    </svg>
  );
}
