import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LoginForm, safeNext } from "@/components/login-form";
import { AuthProvider, storeToken, useAuth } from "@/lib/auth";
import { jsonResponse } from "./fixtures";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/login" }));

function Who() {
  const { user, ready } = useAuth();
  return <p>{ready ? (user?.email ?? "nobody") : "checking"}</p>;
}

describe("auth", () => {
  it("only redirects to paths on this site after login", () => {
    expect(safeNext("/plan?lat=1")).toBe("/plan?lat=1");
    expect(safeNext("//evil.example")).toBe("/sites");
    expect(safeNext("https://evil.example")).toBe("/sites");
    expect(safeNext(null)).toBe("/sites");
  });

  it("ignores an expired saved token", () => {
    storeToken("old", -1);
    vi.stubGlobal("fetch", vi.fn());
    render(<AuthProvider><Who /></AuthProvider>);
    expect(screen.getByText("nobody")).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("drops a token the server rejects", async () => {
    storeToken("revoked", 3600);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail: "invalid token" }, 401)));
    render(<AuthProvider><Who /></AuthProvider>);
    expect(await screen.findByText("nobody")).toBeInTheDocument();
    expect(localStorage.getItem("safeshift.token")).toBeNull();
  });

  it("logs in, stores the token and goes to My sites", async () => {
    const fetchMock = vi.fn(async (url: string) =>
      url.endsWith("/auth/login")
        ? jsonResponse({ access_token: "tok", token_type: "bearer", expires_in: 3600 })
        : jsonResponse({ id: 1, email: "ali@example.com" }),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<AuthProvider><LoginForm /><Who /></AuthProvider>);
    await userEvent.type(screen.getByLabelText("Email"), "ali@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByText("ali@example.com")).toBeInTheDocument();
    expect(push).toHaveBeenCalledWith("/sites");
    expect(JSON.parse(localStorage.getItem("safeshift.token")!).token).toBe("tok");
  });

  it("shows the server's message on a wrong password", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ detail: "wrong email or password" }, 401)));
    render(<AuthProvider><LoginForm /></AuthProvider>);
    await userEvent.type(screen.getByLabelText("Email"), "ali@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("wrong email or password"));
    expect(localStorage.getItem("safeshift.token")).toBeNull();
  });
});
