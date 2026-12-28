const sections = new Set(["overview", "tasks", "workplace", "reviews", "performance", "brief", "history", "profile", "baseline"]);

export const workspaceSection = value => sections.has(value) ? value : "overview";
export const workspaceUrl = (id, section, view, event) => `/internships?${new URLSearchParams({ workspace: id, section, ...(view ? { view } : {}), ...(event ? { event } : {}) })}`;
