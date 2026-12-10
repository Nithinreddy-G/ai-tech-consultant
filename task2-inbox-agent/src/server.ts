import express from "express";
import cors from "cors";
import { z } from "zod";
import fs from "node:fs";
import path from "node:path";
import { emailFixtures, EmailFixture } from "./data.js";

const app = express();
const allowedOrigins = (
  process.env.CORS_ORIGINS || "http://127.0.0.1:8080,http://localhost:8080"
).split(",").map((origin) => origin.trim()).filter(Boolean);

app.use(cors({
  origin: allowedOrigins,
  credentials: false,
}));
app.use(express.json({ limit: "1mb" }));

const TASK1_BASE_URL = process.env.TASK1_BASE_URL || "http://127.0.0.1:8001";
const DATA_PATH = path.resolve(process.cwd(), "task2-inbox-agent/data/inbox-state.json");

type FeedbackAction = "approve" | "edit_send" | "reject" | "escalate";
type InboxDraft = {
  id: string;
  emailId: string;
  category: string;
  subcategory: string;
  urgency: "low" | "normal" | "high";
  risk: "low" | "medium" | "high";
  requestSummary: string;
  suggestedReply: string;
  sources: unknown[];
  approvalRequired: boolean;
  suggestedNextAction: string;
  modelId: string;
  promptVersion: string;
  status: "draft";
};
type Feedback = {
  draftId: string;
  action: FeedbackAction;
  finalReply: string;
  editedReply: string;
  reason: string;
  reviewer: string;
  unchangedFromDraft: boolean;
  actedAt: string;
};

type State = {
  drafts: InboxDraft[];
  feedback: Feedback[];
  counters: Record<string, { consecutive: number; eligible: boolean; enabled: boolean }>;
  sentKeys: string[];
};

const defaultState: State = {
  drafts: [],
  feedback: [],
  counters: {},
  sentKeys: [],
};

function loadState(): State {
  fs.mkdirSync(path.dirname(DATA_PATH), { recursive: true });
  if (!fs.existsSync(DATA_PATH)) return defaultState;
  try {
    return JSON.parse(fs.readFileSync(DATA_PATH, "utf8")) as State;
  } catch {
    return defaultState;
  }
}

let state = loadState();

function saveState() {
  fs.writeFileSync(DATA_PATH, JSON.stringify(state, null, 2));
}

function classify(email: EmailFixture) {
  const category = email.category;
  const risk = email.risk;
  let urgency: "low" | "normal" | "high" = "normal";
  const text = `${email.subject} ${email.body}`.toLowerCase();
  if (text.includes("urgent") || text.includes("outage") || text.includes("charged twice")) {
    urgency = "high";
  }
  if (category === "follow_up") urgency = "low";
  const subcategory = category === "how_to"
    ? "product_setup"
    : category === "troubleshooting"
      ? "technical_issue"
      : category;
  return { category, subcategory, urgency, risk };
}

async function queryKnowledge(question: string) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(`${TASK1_BASE_URL}/api/v1/query`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`Task 1 returned ${response.status}`);
    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

function createDraft(email: EmailFixture, knowledge: any): InboxDraft {
  const classified = classify(email);
  const hasEvidence = knowledge.status === "answered";
  const sources = Array.isArray(knowledge.sources) ? knowledge.sources : [];
  let suggestedReply = "Thank you for your message. ";

  if (!hasEvidence) {
    suggestedReply += "I do not yet have enough documented information to answer confidently. I have escalated this request for human review.";
  } else if (classified.category === "refund_cancellation") {
    suggestedReply += "I understand you are requesting a cancellation or billing adjustment. I can explain the documented cancellation process, but a refund or exception requires a human account review and approval.";
  } else if (classified.category === "complaint") {
    suggestedReply += "I am sorry for the disruption. I will document the issue and make sure the appropriate team investigates it. Please do not share passwords or payment details.";
  } else if (classified.category === "quote_request" || classified.category === "project_request") {
    suggestedReply += "I have reviewed the relevant product documentation. If this request may use an existing setting, we should confirm that first; custom work will need a scoped estimate.";
  } else {
    suggestedReply += `The relevant product guidance is: ${knowledge.answer}`;
  }

  const highRisk = classified.risk === "high";
  return {
    id: cryptoRandomId(),
    emailId: email.id,
    ...classified,
    requestSummary: email.body.slice(0, 220),
    suggestedReply,
    sources,
    approvalRequired: highRisk || !hasEvidence,
    suggestedNextAction: highRisk
      ? "Human account or policy review"
      : hasEvidence
        ? "Reply after reviewer check"
        : "Escalate to human expert",
    modelId: "claude-primary-or-local-fallback",
    promptVersion: "inbox-draft-v1",
    status: "draft",
  };
}

function cryptoRandomId() {
  return `draft-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

app.get("/api/v1/health", (_req, res) => {
  res.json({ status: "ok", service: "task2-inbox-agent", language: "typescript", claudeConfigured: Boolean(process.env.ANTHROPIC_API_KEY) });
});

app.get("/api/v1/emails", (_req, res) => {
  res.json({ count: emailFixtures.length, emails: emailFixtures });
});

const draftRequestSchema = z.object({
  emailId: z.string().min(1),
});

app.post("/api/v1/emails/:emailId/draft", async (req, res) => {
  const parsed = draftRequestSchema.safeParse({ emailId: req.params.emailId });
  if (!parsed.success) {
    res.status(400).json({ error: parsed.error.flatten() });
    return;
  }
  const email = emailFixtures.find((item) => item.id === parsed.data.emailId);
  if (!email) {
    res.status(404).json({ error: "Email fixture not found" });
    return;
  }
  let knowledge: any;
  try {
    knowledge = await queryKnowledge(`${email.subject}. ${email.body}`);
  } catch (error) {
    knowledge = {
      status: "insufficient_evidence",
      answer: "The knowledge service is unavailable.",
      sources: [],
      needs_human: true,
    };
  }
  const draft = createDraft(email, knowledge);
  state.drafts.push(draft);
  saveState();
  res.status(201).json({ draft, knowledge });
});

const reviewSchema = z.object({
  action: z.enum(["approve", "edit_send", "reject", "escalate"]),
  finalReply: z.string().min(1).max(10000),
  editedReply: z.string().max(10000).default(""),
  reason: z.string().max(500).default(""),
  reviewer: z.string().min(2).max(200),
  idempotencyKey: z.string().min(1).max(200).optional(),
});

app.post("/api/v1/drafts/:draftId/review", (req, res) => {
  const parsed = reviewSchema.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: parsed.error.flatten() });
    return;
  }
  const draft = state.drafts.find((item) => item.id === req.params.draftId);
  if (!draft) {
    res.status(404).json({ error: "Draft not found" });
    return;
  }

  if (parsed.data.idempotencyKey && state.sentKeys.includes(parsed.data.idempotencyKey)) {
    res.json({ status: "already_recorded", draftId: draft.id });
    return;
  }

  const unchanged = parsed.data.action === "approve" ||
    (parsed.data.action === "edit_send" && parsed.data.finalReply.trim() === draft.suggestedReply.trim());
  const feedback: Feedback = {
    draftId: draft.id,
    action: parsed.data.action,
    finalReply: parsed.data.finalReply,
    editedReply: parsed.data.editedReply,
    reason: parsed.data.reason,
    reviewer: parsed.data.reviewer,
    unchangedFromDraft: unchanged,
    actedAt: new Date().toISOString(),
  };
  state.feedback.push(feedback);

  const counterKey = draft.category;
  const counter = state.counters[counterKey] || { consecutive: 0, eligible: false, enabled: false };
  if (unchanged && parsed.data.action === "approve") {
    counter.consecutive += 1;
  } else {
    counter.consecutive = 0;
  }
  counter.eligible = counter.consecutive >= 20;
  state.counters[counterKey] = counter;

  if (parsed.data.idempotencyKey) state.sentKeys.push(parsed.data.idempotencyKey);
  saveState();
  res.json({
    status: "recorded",
    feedback,
    autonomy: counter,
  });
});

app.get("/api/v1/drafts/:draftId", (req, res) => {
  const draft = state.drafts.find((item) => item.id === req.params.draftId);
  if (!draft) {
    res.status(404).json({ error: "Draft not found" });
    return;
  }
  res.json({
    draft,
    feedback: state.feedback.filter((item) => item.draftId === draft.id),
  });
});

app.get("/api/v1/autonomy/status", (_req, res) => {
  res.json({ counters: state.counters, globallyEnabled: process.env.AUTONOMY_ENABLED === "true" });
});

const port = Number(process.env.PORT || 8002);
app.listen(port, "0.0.0.0", () => {
  console.log(`Task 2 Inbox Agent listening on port ${port}`);
});
