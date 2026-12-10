import { describe, expect, it } from "vitest";
import { emailFixtures } from "../src/data";
import { parseCorsOrigins } from "../src/cors";

describe("Inbox fixture dataset", () => {
  it("contains at least 50 realistic emails", () => {
    expect(emailFixtures.length).toBeGreaterThanOrEqual(50);
  });

  it("covers every required category", () => {
    const categories = new Set(emailFixtures.map((email) => email.category));
    expect(categories).toEqual(new Set([
      "how_to",
      "troubleshooting",
      "project_request",
      "refund_cancellation",
      "complaint",
      "quote_request",
      "follow_up",
    ]));
  });

  it("marks financial and complaint emails high risk", () => {
    const financial = emailFixtures.filter((email) => email.category === "refund_cancellation");
    const complaints = emailFixtures.filter((email) => email.category === "complaint");
    expect(financial.every((email) => email.risk === "high")).toBe(true);
    expect(complaints.every((email) => email.risk === "high")).toBe(true);
  });
});

describe("CORS origins", () => {
  it("treats a configured asterisk as a wildcard origin", () => {
    expect(parseCorsOrigins("*")).toBe("*");
  });

  it("preserves a specific origin allowlist", () => {
    expect(parseCorsOrigins("https://example.com, https://demo.example.com")).toEqual([
      "https://example.com",
      "https://demo.example.com",
    ]);
  });
});
