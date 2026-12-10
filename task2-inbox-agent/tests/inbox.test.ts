import { describe, expect, it, vi } from "vitest";
import { emailFixtures } from "../src/data";
import { parseCorsOrigins } from "../src/cors";
import {
  buildReviewRequest,
  fetchDraft,
  formatDraftResponse,
} from "../../apps/web/inbox.js";
import {
  DraftServiceError,
  generateDraftContent,
  type DraftFetcher,
} from "../src/drafting";

function draftResponse() {
  return {
    draft: {
      id: "draft-test-1",
      emailId: "how-1",
      category: "how_to",
      subcategory: "product_setup",
      urgency: "normal",
      risk: "low",
      requestSummary: "How do I update the website logo?",
      suggestedReply: "Open the documented logo settings and upload the new image.",
      sources: [{ title: "Website logo settings", url: "https://example.com/logo" }],
      approvalRequired: false,
      suggestedNextAction: "Reply after reviewer check",
      modelId: "claude-sonnet-5-5",
      promptVersion: "inbox-draft-v1",
      status: "draft",
    },
    knowledge: {
      status: "answered",
      answer: "Open Design > Theme Settings to update the logo.",
      sources: [{ title: "Website logo settings", url: "https://example.com/logo" }],
      needs_human: false,
    },
  };
}

function jsonResponse(data: unknown, status = 201) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json" },
  });
}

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

describe("Inbox draft response handling", () => {
  it("accepts a successful Claude-generated draft and displays its review details", async () => {
    const payload = draftResponse();
    const result = await fetchDraft(
      "https://task2.example.com",
      "how-1",
      async () => jsonResponse(payload),
    );

    expect(result.draft.suggestedReply).toBe(payload.draft.suggestedReply);
    expect(result.draft.category).toBe("how_to");
    expect(result.draft.approvalRequired).toBe(false);
    expect(result.draft.sources).toHaveLength(1);

    const display = formatDraftResponse(result);
    expect(display).toContain("Category: how_to");
    expect(display).toContain("Policy approval required: No");
    expect(display).toContain("Website logo settings");
    expect(buildReviewRequest(result.draft, "approve").finalReply).toBe(payload.draft.suggestedReply);
  });

  it("rejects a response missing the suggested reply", async () => {
    const payload = draftResponse();
    const { suggestedReply: _suggestedReply, ...draftWithoutReply } = payload.draft;
    await expect(fetchDraft(
      "https://task2.example.com",
      "how-1",
      async () => jsonResponse({ ...payload, draft: draftWithoutReply }),
    )).rejects.toThrow("missing a suggested reply");
  });

  it("rejects an empty successful API response", async () => {
    await expect(fetchDraft(
      "https://task2.example.com",
      "how-1",
      async () => new Response("", { status: 201 }),
    )).rejects.toThrow("empty API response");
  });

  it("surfaces backend API failures without creating a draft", async () => {
    await expect(fetchDraft(
      "https://task2.example.com",
      "how-1",
      async () => jsonResponse({ error: "Claude is not configured for Task 2." }, 503),
    )).rejects.toThrow("Claude is not configured for Task 2");
  });

  it("rejects an invalid draft response structure", async () => {
    await expect(fetchDraft(
      "https://task2.example.com",
      "how-1",
      async () => jsonResponse({ draft: null, knowledge: {} }),
    )).rejects.toThrow("invalid draft response");
  });

  it("does not allow review when the draft or suggested reply is missing", () => {
    expect(() => buildReviewRequest(null, "approve")).toThrow("valid generated draft");
    const { suggestedReply: _suggestedReply, ...draftWithoutReply } = draftResponse().draft;
    expect(() => buildReviewRequest(draftWithoutReply, "approve")).toThrow("valid generated draft");
  });
});

describe("Claude-backed draft generation", () => {
  it("uses Task 1 evidence and the configured Claude API response", async () => {
    const calls: Array<{ input: string; init?: RequestInit }> = [];
    const fetcher: DraftFetcher = async (input, init) => {
      calls.push({ input, init });
      if (input.endsWith("/api/v1/query")) {
        return jsonResponse({
          status: "answered",
          answer: "Open Design > Theme Settings to update the logo.",
          sources: [{ title: "Website logo settings" }],
          needs_human: false,
        }, 200);
      }
      return jsonResponse({
        content: [{ type: "text", text: "Open Design > Theme Settings to update the logo." }],
      }, 200);
    };

    const result = await generateDraftContent(emailFixtures[0], {
      task1BaseUrl: "https://task1.example.com",
      anthropicApiKey: "test-api-key",
      model: "claude-sonnet-5-5",
      fetcher,
    });

    expect(result.suggestedReply).toBe("Open Design > Theme Settings to update the logo.");
    expect(calls.map((call) => call.input)).toEqual([
      "https://task1.example.com/api/v1/query",
      "https://api.anthropic.com/v1/messages",
    ]);
    expect(new Headers(calls[1].init?.headers).get("x-api-key")).toBe("test-api-key");
  });

  it("fails explicitly when Task 2 has no configured Claude API key", async () => {
    await expect(generateDraftContent(emailFixtures[0], {
      task1BaseUrl: "https://task1.example.com",
      anthropicApiKey: "",
      model: "claude-sonnet-5-5",
      fetcher: async () => {
        throw new Error("Claude should not be called without a key.");
      },
    })).rejects.toBeInstanceOf(DraftServiceError);
  });

  it("explains insufficient Claude credits and logs provider details without the API key", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      await expect(generateDraftContent(emailFixtures[0], {
        task1BaseUrl: "https://task1.example.com",
        anthropicApiKey: "test-api-key",
        model: "claude-sonnet-5-5",
        fetcher: async (input) => input.endsWith("/api/v1/query")
          ? jsonResponse({
            status: "answered",
            answer: "Documented evidence.",
            sources: [],
            needs_human: false,
          }, 200)
          : jsonResponse({
            type: "error",
            error: {
              type: "invalid_request_error",
              message: "Your credit balance is too low to access the Anthropic API.",
            },
          }, 400),
      })).rejects.toMatchObject({
        message: "Claude API credits are insufficient. Add API credits in Anthropic Console under Plans & Billing, then try again.",
        status: 503,
      });

      expect(errorSpy).toHaveBeenCalledWith("Claude API request failed", {
        status: 400,
        type: "invalid_request_error",
        message: "Your credit balance is too low to access the Anthropic API.",
      });
      expect(JSON.stringify(errorSpy.mock.calls)).not.toContain("test-api-key");
    } finally {
      errorSpy.mockRestore();
    }
  });
});
