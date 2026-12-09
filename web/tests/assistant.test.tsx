import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Assistant, Formatted } from "@/components/assistant";
import { jsonResponse } from "./fixtures";

// jsdom has no scrolling.
Element.prototype.scrollIntoView = vi.fn();

describe("Formatted", () => {
  it("renders bold and lists without interpreting HTML", () => {
    const { container } = render(<Formatted text={"**Stop** 12:00–14:00.\n- Water\n- Shade\n<img src=x onerror=alert(1)>"} />);
    expect(container.querySelector("strong")).toHaveTextContent("Stop");
    expect(container.querySelector("em")).toBeNull();
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("img")).toBeNull();
    expect(container).toHaveTextContent("<img src=x onerror=alert(1)>");
  });
});

describe("Assistant", () => {
  it("asks a starter question and shows the answer with its sources", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({ answer: "Lusail tomorrow: **safe all day**.", sources: ["Site forecast"] }),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<Assistant />);
    await userEvent.click(screen.getByRole("button", { name: /Lusail tomorrow/ }));
    expect(await screen.findByText("safe all day")).toBeInTheDocument();
    expect(screen.getByText("Site forecast")).toBeInTheDocument();
    const body = JSON.parse(String((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body));
    expect(body.messages).toEqual([{ role: "user", content: "When can my crew work outside in Lusail tomorrow?" }]);
  });

  it("sends earlier turns with a follow-up and lets Arabic flow right to left", async () => {
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(async () => jsonResponse({ answer: "Safe all day.", sources: [] }))
      .mockImplementationOnce(async () => jsonResponse({ answer: "آمن طوال اليوم.", sources: [] }));
    vi.stubGlobal("fetch", fetchMock);
    render(<Assistant />);
    const box = screen.getByLabelText("Your question");
    expect(box).toHaveAttribute("dir", "auto");
    await userEvent.type(box, "Dukhan today?{Enter}");
    await screen.findByText("Safe all day.");
    await userEvent.type(box, "وماذا عن الغد؟{Enter}");
    const reply = await screen.findByText("آمن طوال اليوم.");
    expect(reply.closest("[dir]")).toHaveAttribute("dir", "auto");
    // No English text inside the bubble ahead of the Arabic, or the browser would pick left-to-right.
    expect(reply.closest("div[dir]")?.textContent?.trim().startsWith("آمن")).toBe(true);
    const body = JSON.parse(String(fetchMock.mock.calls[1][1].body));
    expect(body.messages.map((m: { role: string }) => m.role)).toEqual(["user", "assistant", "user"]);
  });

  it("shows the server's message when the assistant can't answer", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse({ detail: "the assistant isn't set up yet" }, 503)));
    render(<Assistant />);
    await userEvent.type(screen.getByLabelText("Your question"), "hi{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("isn't set up yet");
  });
});

describe("Formatted italics", () => {
  it("renders *italic* source notes", () => {
    const { container } = render(<Formatted text={"Safe all day.\n*Data used: Forecast for Lusail.*"} />);
    expect(container.querySelector("em")).toHaveTextContent("Data used: Forecast for Lusail.");
    expect(container).not.toHaveTextContent("*");
  });
});
