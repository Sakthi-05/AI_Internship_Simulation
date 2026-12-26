import ManagerSatisfaction from "./ManagerSatisfaction";

export default function StatusStrip({ company, project, sprintNumber, satisfaction, managerName }) {
  const path = company && project
    ? `${slugify(company.name)}/${slugify(project.title)}`
    : "no-active-simulation";

  return (
    <div className="flex min-w-0 items-center gap-2 whitespace-nowrap text-xs">
      <span className="font-semibold text-text">{company?.name || "Internship"}</span>
      <span className="text-text-faint">/</span>
      <span className="max-w-[300px] truncate text-text-muted">{project?.title || path}</span>
      {sprintNumber ? <span className="rounded-md bg-surface-3 px-2 py-1 text-[11px] font-medium text-text-muted">Sprint {sprintNumber} / 4</span> : null}

      {satisfaction && (
        <span className="ml-auto flex shrink-0 items-center gap-2 text-text-muted">
          {managerName || "Manager"}
          <ManagerSatisfaction category={satisfaction} />
        </span>
      )}
    </div>
  );
}

function slugify(str) {
  return str
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "");
}
