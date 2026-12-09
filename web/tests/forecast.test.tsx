import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ForecastView } from "@/components/forecast";
import { forecast } from "./fixtures";

describe("ForecastView", () => {
  it("leads with the day's verdict for the place", () => {
    render(<ForecastView forecast={forecast()} place="Lusail" />);
    expect(
      screen.getByText("Thu 10 Dec at Lusail: Work 10:00–12:00. Take care 12:00–13:00. Stop 13:00–14:00."),
    ).toBeInTheDocument();
    expect(screen.getByText(/3\.5 km away/)).toBeInTheDocument();
  });

  it("draws a 24-hour ribbon per day, blank where there is no forecast", () => {
    render(<ForecastView forecast={forecast()} place="Lusail" />);
    const cells = screen.getAllByRole("listitem");
    expect(cells).toHaveLength(24);
    expect(cells[13]).toHaveAttribute("title", "13:00: Stop, WBGT 33.2 °C");
    expect(cells[3]).toHaveAttribute("title", "03:00: no forecast");
    expect(screen.getByText("Hottest at 13:00, 33.2 °C WBGT.")).toBeInTheDocument();
  });

  it("shows the hour under the pointer on the WBGT curve", async () => {
    render(<ForecastView forecast={forecast()} place="Lusail" />);
    const svg = screen.getByRole("img", { name: /WBGT over the next 4 hours/ });
    svg.getBoundingClientRect = () => ({ left: 0, width: 1000, top: 0, height: 260, right: 1000, bottom: 260, x: 0, y: 0, toJSON: () => ({}) });
    await userEvent.pointer({ target: svg, coords: { clientX: 995, clientY: 100 } });
    expect(screen.getByText(/Thu 10 Dec, 13:00:/)).toHaveTextContent("33.2 °C, stop");
  });

  it("explains each hour's status in the table", () => {
    render(<ForecastView forecast={forecast()} place="Lusail" />);
    expect(screen.getByText("WBGT above 32.1 °C")).toBeInTheDocument();
  });

  it("warns when the forecast is stale and not otherwise", () => {
    const { rerender } = render(<ForecastView forecast={forecast()} place="Lusail" />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    rerender(<ForecastView forecast={forecast({ stale: true })} place="Lusail" />);
    expect(screen.getByRole("alert")).toHaveTextContent(/more than 18 hours old/);
  });

  it("says so when there is no forecast", () => {
    render(<ForecastView forecast={forecast({ hours: [], days: [] })} place="Lusail" />);
    expect(screen.getByText(/no forecast stored/)).toBeInTheDocument();
  });
});
