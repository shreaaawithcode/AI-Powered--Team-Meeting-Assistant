// Display metadata for the four personas. Names and roles match backend/agents.py.
export const AGENTS = {
  pm: { key: "pm", name: "Project Manager", short: "PM", color: "#B7791F", cls: "text-pm", bg: "bg-pm" },
  backend: { key: "backend", name: "Backend Engineer", short: "Backend", color: "#2F5FD0", cls: "text-backend", bg: "bg-backend" },
  frontend: { key: "frontend", name: "Frontend Engineer", short: "Frontend", color: "#7C4DCC", cls: "text-frontend", bg: "bg-frontend" },
  mobile: { key: "mobile", name: "Mobile Engineer", short: "Mobile", color: "#C0396B", cls: "text-mobile", bg: "bg-mobile" },
};
export const AGENT_KEYS = ["pm", "backend", "frontend", "mobile"];
export const agentName = (key) => (AGENTS[key] ? AGENTS[key].name : key === "user" ? "You" : key || "Unassigned");
export const agentColor = (key) => (AGENTS[key] ? AGENTS[key].color : "#8892A6");

export const TASK_STATUS = { todo: "To do", in_progress: "In progress", blocked: "Blocked", done: "Done" };
export const PRIORITIES = ["low", "medium", "high", "critical"];
export const label = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1).replaceAll("_", " ") : "");
