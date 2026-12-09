import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AccuracyView } from "@/components/accuracy-view";
import type { Accuracy, Variant } from "@/lib/accuracy";

// Hand-written report in the API's shape. Not real results.
const variant = (mae: number, missed: number): Variant => ({
  temperature: { mae: 1, bias: 0, rmse: 1 },
  dewpoint: { mae: 1.5, bias: 0, rmse: 2 },
  wbgt: { mae, bias: 0.3, rmse: 1 },
  status: {
    accuracy: 0.85,
    stop_hours: 100,
    missed_stop: missed,
    false_stop: 20,
    missed_caution_or_stop: 30,
    confusion: [
      [500, 30, 2],
      [40, 90, 25],
      [1, missed - 1, 100 - missed],
    ],
  },
  wbgt_bias_by_hour: { "12": 0.9, "7": -0.3 },
});

const report = (deployed: boolean): Accuracy => ({
  created_at: "2026-12-09T07:47:23Z",
  deployed,
  reason: "whatever the server says",
  report: {
    train: { rows: 13000, start: "2025-12-01", end: "2026-08-31" },
    test: { rows: 4000, start: "2026-09-01", end: "2026-11-30" },
    stations: ["OTBD", "OTHH"],
    rule: "",
    variants: { raw: variant(0.82, 12), boosted: variant(0.9, 10), deployed: variant(0.92, 9) },
  },
});

describe("AccuracyView", () => {
  it("says the raw forecast is in use when the correction failed", () => {
    render(<AccuracyView a={report(false)} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("The raw forecast is in use");
    expect(screen.getByText(/did not pass its test/)).toBeInTheDocument();
    // Raw numbers drive the summary: 100 stop hours, 88 called stop, 11 caution, 1 safe.
    expect(screen.getByText(/it said stop for 88, take care for 11 and safe for 1/)).toBeInTheDocument();
  });

  it("uses the deployed numbers when the correction passed", () => {
    render(<AccuracyView a={report(true)} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("correction is in use");
    expect(screen.getByText(/it said stop for 91/)).toBeInTheDocument();
  });

  it("lists every version that was tried", () => {
    render(<AccuracyView a={report(false)} />);
    expect(screen.getByRole("rowheader", { name: "Raw forecast" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Higher of raw and gradient boosting" })).toBeInTheDocument();
    expect(screen.getByText("12 of 100")).toBeInTheDocument();
  });
});
