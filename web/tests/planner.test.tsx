import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Planner } from "@/components/planner";
import { AuthProvider, storeToken } from "@/lib/auth";
import { forecast, jsonResponse } from "./fixtures";

const nav = vi.hoisted(() => ({ params: new URLSearchParams(), push: vi.fn() }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => nav.params,
  useRouter: () => ({ push: nav.push }),
  usePathname: () => "/plan",
}));

function renderPlanner() {
  return render(
    <AuthProvider>
      <Planner />
    </AuthProvider>,
  );
}

describe("Planner", () => {
  beforeEach(() => {
    nav.params = new URLSearchParams();
    nav.push.mockReset();
  });

  it("asks for a location when none is given", () => {
    renderPlanner();
    expect(screen.getByText(/Pick a place above/)).toBeInTheDocument();
  });

  it("navigates when a place is picked", async () => {
    renderPlanner();
    await userEvent.click(screen.getByRole("button", { name: "Lusail" }));
    expect(nav.push).toHaveBeenCalledWith("/plan?lat=25.4200&lon=51.4900");
  });

  it("loads and shows the forecast for lat/lon in the URL", async () => {
    nav.params = new URLSearchParams("lat=25.2854&lon=51.531");
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(forecast()));
    vi.stubGlobal("fetch", fetchMock);
    renderPlanner();
    // Close to the Doha quick pick, so the verdict names Doha.
    expect(await screen.findByText(/^Thu 10 Dec at Doha: Work 10:00–12:00\./)).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toContain("/forecast?lat=25.2854&lon=51.531");
    expect(screen.getByText(/to save this location/)).toBeInTheDocument(); // logged out
  });

  it("names a spot by the nearest place when it isn't one", async () => {
    nav.params = new URLSearchParams("lat=25.22&lon=51.45") // about 11 km from Doha;
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(forecast())));
    renderPlanner();
    expect(await screen.findByText(/^Thu 10 Dec at this spot near Doha:/)).toBeInTheDocument();
  });

  it("explains a slow first load while the server wakes", async () => {
    nav.params = new URLSearchParams("lat=25.2854&lon=51.531");
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {}))); // never answers
    vi.useFakeTimers();
    try {
      renderPlanner();
      await act(async () => vi.advanceTimersByTime(100));
      expect(screen.getByRole("status")).toHaveTextContent("Loading the forecast…");
      await act(async () => vi.advanceTimersByTime(5000));
      expect(screen.getByRole("status")).toHaveTextContent(/Waking the SafeShift server/);
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows the server's message for a point outside Qatar", async () => {
    nav.params = new URLSearchParams("lat=26.3&lon=50.55");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail: "SafeShift only covers Qatar" }, 422)));
    renderPlanner();
    expect(await screen.findByRole("alert")).toHaveTextContent("SafeShift only covers Qatar");
  });

  it("lets a signed-in user save the site", async () => {
    nav.params = new URLSearchParams("lat=25.2854&lon=51.531");
    storeToken("tok", 3600);
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/auth/me")) return jsonResponse({ id: 1, email: "ali@example.com" });
      if (url.endsWith("/sites") && init?.method === "POST") {
        return jsonResponse({ id: 5, ...JSON.parse(String(init.body)), created_at: "2026-12-10T00:00:00Z" }, 201);
      }
      return jsonResponse(forecast());
    });
    vi.stubGlobal("fetch", fetchMock);
    renderPlanner();
    await userEvent.type(await screen.findByLabelText("Site name"), "Lusail tower");
    await userEvent.click(screen.getByRole("button", { name: "Save to My sites" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved to My sites.");
    const post = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ name: "Lusail tower", lat: 25.2854, lon: 51.531 });
  });
});
