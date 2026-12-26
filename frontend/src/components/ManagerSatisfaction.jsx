const tones = {
  Satisfied: "bg-mood-good/10 text-mood-good",
  Neutral: "bg-surface-3 text-text-muted",
  Dissatisfied: "bg-mood-bad/10 text-mood-bad",
};

export default function ManagerSatisfaction({ category }) {
  if (!Object.hasOwn(tones, category)) return null;
  return (
    <span role="status" className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${tones[category]}`}>
      <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />
      <span className="sr-only">Manager satisfaction </span>{category}
    </span>
  );
}
