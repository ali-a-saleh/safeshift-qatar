// Typed client for the SafeShift API. Types come from the backend's OpenAPI description
// (npm run gen:api), so a change on the backend shows up here as a type error.

import type { components } from "./api-types";

type S = components["schemas"];
export type Forecast = S["ForecastOut"];
export type Hour = S["HourOut"];
export type Day = S["DayOut"];
export type MapTimes = S["MapTimesOut"];
export type Site = S["SiteOut"];
export type User = S["UserOut"];
export type Token = S["TokenOut"];
export type Status = Hour["status"];
export type ChatMessage = S["ChatMessage"];
export type AssistantAnswer = S["AssistantOut"];

export type MapFeature = {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] };
  properties: {
    id: number;
    wbgt: number | null;
    temperature: number | null;
    humidity: number | null;
    status: Status;
    reasons: string[];
  };
};
export type MapLayer = { type: "FeatureCollection"; time: string; features: MapFeature[] };

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);

/** An HTTP error from the API, with the server's message when it sent one. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function messageFrom(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    // FastAPI validation errors: a list of {loc, msg}.
    if (Array.isArray(body.detail) && body.detail[0]?.msg) {
      const first = body.detail[0];
      const field = first.loc?.[first.loc.length - 1];
      return field ? `${field}: ${first.msg}` : first.msg;
    }
  } catch {
    // not JSON
  }
  return `request failed (${res.status})`;
}

type Options = { token?: string | null; method?: string; body?: unknown; signal?: AbortSignal };

export async function request<T>(path: string, opts: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      signal: opts.signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "Can't reach the SafeShift server. Check your connection.");
  }
  if (!res.ok) throw new ApiError(res.status, await messageFrom(res));
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const q = (params: Record<string, string | number>) =>
  new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)])).toString();

export const api = {
  mapTimes: (signal?: AbortSignal) => request<MapTimes>("/map/times", { signal }),
  mapLayer: (time: string, signal?: AbortSignal) =>
    request<MapLayer>(`/map/wbgt?${q({ time })}`, { signal }),
  forecast: (lat: number, lon: number, signal?: AbortSignal) =>
    request<Forecast>(`/forecast?${q({ lat, lon })}`, { signal }),

  assistant: (messages: ChatMessage[], signal?: AbortSignal) =>
    request<AssistantAnswer>("/assistant", { method: "POST", body: { messages }, signal }),

  register: (email: string, password: string) =>
    request<User>("/auth/register", { method: "POST", body: { email, password } }),
  login: (email: string, password: string) =>
    request<Token>("/auth/login", { method: "POST", body: { email, password } }),
  me: (token: string) => request<User>("/auth/me", { token }),

  sites: (token: string) => request<Site[]>("/sites", { token }),
  addSite: (token: string, site: { name: string; lat: number; lon: number }) =>
    request<Site>("/sites", { token, method: "POST", body: site }),
  deleteSite: (token: string, id: number) =>
    request<void>(`/sites/${id}`, { token, method: "DELETE" }),
};
