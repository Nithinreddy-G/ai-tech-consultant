import { z } from "zod";
import type { EmailFixture } from "./data.js";

export const task1KnowledgeSchema = z.object({
  status: z.enum(["answered", "insufficient_evidence"]),
  answer: z.string(),
  sources: z.array(z.unknown()),
  needs_human: z.boolean(),
}).passthrough();

const claudeResponseSchema = z.object({
  content: z.array(z.object({
    type: z.string(),
    text: z.string().optional(),
  }).passthrough()),
}).passthrough();

const claudeErrorSchema = z.object({
  error: z.object({
    type: z.string().optional(),
    message: z.string().optional(),
  }).passthrough(),
}).passthrough();

export type Task1Knowledge = z.infer<typeof task1KnowledgeSchema>;
export type DraftFetcher = (input: string, init?: RequestInit) => Promise<Response>;

export class DraftServiceError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "DraftServiceError";
  }
}

type DraftContentOptions = {
  task1BaseUrl: string;
  anthropicApiKey?: string;
  model: string;
  fetcher?: DraftFetcher;
};

async function getKnowledge(
  email: EmailFixture,
  task1BaseUrl: string,
  fetcher: DraftFetcher,
): Promise<Task1Knowledge> {
  let response: Response;
  try {
    response = await fetcher(`${task1BaseUrl}/api/v1/query`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question: `${email.subject}. ${email.body}` }),
      signal: AbortSignal.timeout(15000),
    });
  } catch {
    throw new DraftServiceError("Knowledge Brain service is unavailable.", 502);
  }

  if (!response.ok) {
    throw new DraftServiceError(`Knowledge Brain returned HTTP ${response.status}.`, 502);
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new DraftServiceError("Knowledge Brain returned an invalid response.", 502);
  }

  const parsed = task1KnowledgeSchema.safeParse(payload);
  if (!parsed.success) {
    throw new DraftServiceError("Knowledge Brain returned an invalid response.", 502);
  }
  return parsed.data;
}

export async function generateDraftContent(
  email: EmailFixture,
  options: DraftContentOptions,
): Promise<{ knowledge: Task1Knowledge; suggestedReply: string; model: string }> {
  const apiKey = options.anthropicApiKey?.trim();
  if (!apiKey) {
    throw new DraftServiceError(
      "Claude is not configured for Task 2. Add ANTHROPIC_API_KEY in the Render service environment.",
      503,
    );
  }

  const fetcher = options.fetcher ?? fetch;
  const knowledge = await getKnowledge(email, options.task1BaseUrl, fetcher);
  let response: Response;
  try {
    response = await fetcher("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "anthropic-version": "2023-06-01",
        "x-api-key": apiKey,
      },
      body: JSON.stringify({
        model: options.model,
        max_tokens: 700,
        system: [
          "Write a concise, professional customer email reply.",
          "Use only the supplied Knowledge Brain evidence for product claims.",
          "Never invent capabilities, prices, refund decisions, timelines, or policy.",
          "If evidence is insufficient or requires human review, say so and direct the customer to human review.",
          "Return only the email reply text, without a heading or markdown.",
        ].join(" "),
        messages: [{
          role: "user",
          content: JSON.stringify({
            category: email.category,
            risk: email.risk,
            email: { subject: email.subject, body: email.body },
            knowledge: {
              status: knowledge.status,
              answer: knowledge.answer,
              sources: knowledge.sources,
              needsHuman: knowledge.needs_human,
            },
          }),
        }],
      }),
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new DraftServiceError("Claude API is unavailable.", 502);
  }

  if (!response.ok) {
    let errorDetails: { type?: string; message?: string } | undefined;
    try {
      const payload: unknown = await response.json();
      const parsedError = claudeErrorSchema.safeParse(payload);
      if (parsedError.success) errorDetails = parsedError.data.error;
    } catch {
      // Keep the public failure response stable when the provider body is not JSON.
    }
    if (errorDetails) {
      console.error("Claude API request failed", {
        status: response.status,
        type: errorDetails.type,
        message: errorDetails.message?.replace(/\s+/g, " ").slice(0, 300),
      });
    }
    if (errorDetails?.message?.toLowerCase().includes("credit balance is too low")) {
      throw new DraftServiceError(
        "Claude API credits are insufficient. Add API credits in Anthropic Console under Plans & Billing, then try again.",
        503,
      );
    }
    throw new DraftServiceError(`Claude API returned HTTP ${response.status}.`, 502);
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new DraftServiceError("Claude API returned an invalid response.", 502);
  }

  const parsed = claudeResponseSchema.safeParse(payload);
  if (!parsed.success) {
    throw new DraftServiceError("Claude API returned an invalid response.", 502);
  }

  const suggestedReply = parsed.data.content
    .filter((block) => block.type === "text")
    .map((block) => block.text ?? "")
    .join("\n")
    .trim();
  if (!suggestedReply) {
    throw new DraftServiceError("Claude returned an empty draft.", 502);
  }

  return { knowledge, suggestedReply, model: options.model };
}
