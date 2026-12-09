import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ForecastView } from "@/components/forecast";
import { forecast } from "./fixtures";

describe("ForecastView", () => {
  it("shows the day summary, best window and peak", () => {
    render(<ForecastView forecast={forecast()} />);
    expect(screen.getByRole("heading", { name: "Thu 10 Dec" })).toBeInTheDocument();
    expect(screen.getByText("10:00–12:00")).toBeInTheDocument();
    expect(screen.getByText(/2 safe · 1 caution · 1 stop/)).toBeInTheDocument();
    expect(screen.getByText(/33\.2 °C/, { selector: "dd" })).toHaveTextContent("33.2 °C at 13:00");
    expect(screen.getByText(/3\.5 km away/)).toBeInTheDocument();
  });

  it("draws one bar per hour with a readable label", () => {
    const { container } = render(<ForecastView forecast={forecast()} />);
    const titles = [...container.querySelectorAll("svg rect title")].map((t) => t.textContent);
    expect(titles).toHaveLength(4);
    expect(titles[3]).toBe("Thu 10 Dec, 13:00: WBGT 33.2 °C, Stop");
  });

  it("explains each hour's status in the table", () => {
    render(<ForecastView forecast={forecast()} />);
    expect(screen.getByText("WBGT above 32.1 °C")).toBeInTheDocument();
  });

  it("warns when the forecast is stale and not otherwise", () => {
    const { rerender } = render(<ForecastView forecast={forecast()} />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    rerender(<ForecastView forecast={forecast({ stale: true })} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/more than 18 hours old/);
  });

  it("says so when there is no forecast", () => {
    render(<ForecastView forecast={forecast({ hours: [], days: [] })} />);
    expect(screen.getByText(/No forecast is stored/)).toBeInTheDocument();
  });
});
