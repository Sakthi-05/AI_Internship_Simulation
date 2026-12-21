const sections = new Set(["overview", "tasks", "workplace", "reviews", "performance", "brief", "history", "profile"]);

export const workspaceSection = value => sections.has(value) ? value : "overview";
export const workspaceUrl = (id, section) => `/internships?${new URLSearchParams({ workspace: id, section })}`;
