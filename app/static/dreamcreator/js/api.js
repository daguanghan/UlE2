import { getToken } from "./auth.js";

export class ApiClient {
  constructor(baseUrl = "") {
    this.baseUrl = baseUrl;
  }

  async request(path, options = {}) {
    const headers = Object.assign(
      {
        "Content-Type": "application/json",
      },
      options.headers || {}
    );
    const token = getToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    const response = await fetch(`${this.baseUrl}${path}`, {
      ...options,
      headers,
    });

    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json") ? await response.json() : null;

    if (!response.ok) {
      const message = payload?.detail || payload?.message || response.statusText;
      throw new Error(message || "Request failed");
    }

    return payload;
  }

  getGraph(limit = 120) {
    return this.request(`/v1/dreamcreator/graph?limit=${limit}`);
  }

  submitIdea(payload) {
    return this.request("/v1/dreamcreator/ideas", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  getLeaderboard(limit = 10) {
    return this.request(`/v1/dreamcreator/leaderboard?limit=${limit}`);
  }

  getCategories() {
    return this.request("/v1/dreamcreator/graph/categories");
  }
}
