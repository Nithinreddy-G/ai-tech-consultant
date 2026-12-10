function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function readErrorMessage(data, fallback) {
  if (!isRecord(data)) return fallback;
  const message = data.error || data.detail;
  return typeof message === "string" && message.trim() ? message : fallback;
}

async function readTask2Response(response) {
  const text = await response.text();
  if (!text.trim()) {
    throw new Error("Task 2 returned an empty API response.");
  }

  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("Task 2 returned invalid JSON.");
  }

  if (!response.ok) {
    throw new Error(readErrorMessage(data, `Task 2 request failed (HTTP ${response.status}).`));
  }
  return data;
}

export function validateDraftResponse(payload) {
  if (!isRecord(payload) || !isRecord(payload.draft)) {
    throw new Error("Task 2 returned an invalid draft response.");
  }

  const { draft, knowledge } = payload;
  if (typeof draft.id !== "string" || !draft.id.trim()) {
    throw new Error("Draft response is missing its draft ID.");
  }
  if (typeof draft.suggestedReply !== "string" || !draft.suggestedReply.trim()) {
    throw new Error("Draft response is missing a suggested reply.");
  }
  if (typeof draft.category !== "string" || !draft.category.trim()) {
    throw new Error("Draft response is missing its category.");
  }
  if (typeof draft.approvalRequired !== "boolean" || draft.status !== "draft") {
    throw new Error("Task 2 returned an invalid draft response.");
  }
  if (!Array.isArray(draft.sources)) {
    throw new Error("Draft response contains invalid sources.");
  }
  if (
    !isRecord(knowledge) ||
    !["answered", "insufficient_evidence"].includes(knowledge.status) ||
    typeof knowledge.answer !== "string" ||
    !Array.isArray(knowledge.sources)
  ) {
    throw new Error("Draft response contains invalid Knowledge Brain results.");
  }

  return { draft, knowledge };
}

export async function fetchDraft(task2BaseUrl, emailId, fetchImpl = fetch) {
  if (typeof emailId !== "string" || !emailId.trim()) {
    throw new Error("Select an email before generating a draft.");
  }

  let response;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 50000);
  try {
    response = await fetchImpl(
      `${task2BaseUrl}/api/v1/emails/${encodeURIComponent(emailId)}/draft`,
      { method: "POST", signal: controller.signal },
    );
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error("Draft generation timed out. Please try again.");
    }
    const detail = error instanceof Error ? error.message : "Network error";
    throw new Error(`Unable to reach Task 2 API: ${detail}`);
  } finally {
    clearTimeout(timeout);
  }
  return validateDraftResponse(await readTask2Response(response));
}

export function buildReviewRequest(draft, action, reviewer = "Demo Reviewer") {
  if (
    !isRecord(draft) ||
    typeof draft.id !== "string" ||
    !draft.id.trim() ||
    draft.status !== "draft" ||
    typeof draft.suggestedReply !== "string" ||
    !draft.suggestedReply.trim()
  ) {
    throw new Error("A valid generated draft is required before review.");
  }
  if (!["approve", "escalate"].includes(action)) {
    throw new Error("Unsupported draft review action.");
  }

  return {
    action,
    finalReply: draft.suggestedReply,
    editedReply: "",
    reason: action === "escalate" ? "Needs human expert" : "",
    reviewer,
    idempotencyKey: `demo-${draft.id}-${action}`,
  };
}

export function formatDraftResponse(response, reviewStatus = "Awaiting human approval") {
  const { draft, knowledge } = response;
  const sourceLines = draft.sources.map((source, index) => {
    const title = isRecord(source) && typeof source.title === "string"
      ? source.title
      : `Source ${index + 1}`;
    const url = isRecord(source) && typeof source.url === "string" ? source.url : "";
    return `- ${title}${url ? ` (${url})` : ""}`;
  });

  return [
    `Category: ${draft.category}`,
    `Risk: ${draft.risk || "unspecified"} | Urgency: ${draft.urgency || "unspecified"}`,
    `Policy approval required: ${draft.approvalRequired ? "Yes" : "No"}`,
    `Draft status: ${draft.status}`,
    `Review status: ${reviewStatus}`,
    `Suggested reply:\n${draft.suggestedReply}`,
    `Knowledge status: ${knowledge.status}`,
    `Sources:\n${sourceLines.length ? sourceLines.join("\n") : "No supporting sources."}`,
  ].join("\n\n");
}

async function fetchEmails(task2BaseUrl, fetchImpl = fetch) {
  let response;
  try {
    response = await fetchImpl(`${task2BaseUrl}/api/v1/emails`);
  } catch (error) {
    const detail = error instanceof Error ? error.message : "Network error";
    throw new Error(`Unable to reach Task 2 API: ${detail}`);
  }
  const data = await readTask2Response(response);
  if (!isRecord(data) || !Array.isArray(data.emails) || data.emails.length === 0) {
    throw new Error("Task 2 returned no inbox emails.");
  }
  if (data.emails.some((email) =>
    !isRecord(email) ||
    typeof email.id !== "string" ||
    typeof email.subject !== "string" ||
    typeof email.body !== "string" ||
    typeof email.category !== "string"
  )) {
    throw new Error("Task 2 returned an invalid inbox response.");
  }
  return data.emails;
}

async function submitReview(task2BaseUrl, draft, action, fetchImpl = fetch) {
  const body = buildReviewRequest(draft, action);
  let response;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 20000);
  try {
    response = await fetchImpl(
      `${task2BaseUrl}/api/v1/drafts/${encodeURIComponent(draft.id)}/review`,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      },
    );
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error("Draft review timed out. Please try again.");
    }
    const detail = error instanceof Error ? error.message : "Network error";
    throw new Error(`Unable to reach Task 2 API: ${detail}`);
  } finally {
    clearTimeout(timeout);
  }

  const data = await readTask2Response(response);
  if (!isRecord(data) || !["recorded", "already_recorded"].includes(data.status)) {
    throw new Error("Task 2 returned an invalid review response.");
  }
  return data;
}

export function initializeInbox(task2BaseUrl) {
  const emailSelect = document.getElementById("emailSelect");
  const emailBody = document.getElementById("emailBody");
  const draftOutput = document.getElementById("draftOutput");
  const makeDraftButton = document.getElementById("makeDraft");
  const approveButton = document.getElementById("approveDraft");
  const escalateButton = document.getElementById("escalateDraft");
  if (!emailSelect || !emailBody || !draftOutput || !makeDraftButton || !approveButton || !escalateButton) {
    return;
  }

  let currentResponse = null;
  let reviewRecorded = false;
  const reviewButtons = [approveButton, escalateButton];

  function setReviewEnabled(enabled) {
    reviewButtons.forEach((button) => {
      button.disabled = !enabled;
    });
  }

  function clearDraft(message) {
    currentResponse = null;
    reviewRecorded = false;
    setReviewEnabled(false);
    draftOutput.textContent = message;
  }

  emailSelect.addEventListener("change", () => {
    const selected = emailSelect.selectedOptions[0];
    emailBody.textContent = selected ? selected.dataset.body || "" : "";
    clearDraft("Select an email and generate a draft.");
  });

  makeDraftButton.addEventListener("click", async () => {
    clearDraft("Generating a Claude draft...");
    makeDraftButton.disabled = true;
    const originalText = makeDraftButton.textContent;
    makeDraftButton.textContent = "Drafting...";
    try {
      currentResponse = await fetchDraft(task2BaseUrl, emailSelect.value);
      setReviewEnabled(true);
      draftOutput.textContent = formatDraftResponse(currentResponse);
    } catch (error) {
      currentResponse = null;
      setReviewEnabled(false);
      const message = error instanceof Error ? error.message : "Unexpected draft generation error.";
      draftOutput.textContent = `Draft generation failed: ${message}`;
    } finally {
      makeDraftButton.disabled = emailSelect.options.length === 0;
      makeDraftButton.textContent = originalText;
    }
  });

  async function reviewDraft(action, button) {
    if (!currentResponse || reviewRecorded) {
      setReviewEnabled(false);
      draftOutput.textContent = "Generate a valid draft before approving or escalating.";
      return;
    }

    setReviewEnabled(false);
    const originalText = button.textContent;
    button.textContent = action === "approve" ? "Sending..." : "Escalating...";
    try {
      const result = await submitReview(task2BaseUrl, currentResponse.draft, action);
      reviewRecorded = true;
      const status = action === "approve"
        ? "Approval / send recorded"
        : "Escalation recorded for human review";
      draftOutput.textContent = formatDraftResponse(currentResponse, `${status} (${result.status})`);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Unexpected review error.";
      draftOutput.textContent = `${formatDraftResponse(currentResponse)}\n\nReview failed: ${message}`;
      setReviewEnabled(true);
    } finally {
      button.textContent = originalText;
      if (reviewRecorded) setReviewEnabled(false);
    }
  }

  approveButton.addEventListener("click", () => reviewDraft("approve", approveButton));
  escalateButton.addEventListener("click", () => reviewDraft("escalate", escalateButton));

  fetchEmails(task2BaseUrl)
    .then((emails) => {
      for (const email of emails) {
        const option = document.createElement("option");
        option.value = email.id;
        option.textContent = `${email.category}: ${email.subject}`;
        option.dataset.body = `${email.subject}\n\n${email.body}`;
        emailSelect.append(option);
      }
      makeDraftButton.disabled = false;
      emailSelect.dispatchEvent(new Event("change"));
    })
    .catch((error) => {
      const message = error instanceof Error ? error.message : "Unexpected inbox error.";
      emailBody.textContent = `Inbox unavailable: ${message}`;
      makeDraftButton.disabled = true;
      clearDraft(`Inbox unavailable: ${message}`);
    });
}

if (typeof document !== "undefined" && document.getElementById("emailSelect")) {
  const apiConfig = window.AI_TECH_CONSULTANT_CONFIG || {};
  const apiHost = window.location.hostname || "127.0.0.1";
  initializeInbox(apiConfig.task2 || `http://${apiHost}:8002`);
}
