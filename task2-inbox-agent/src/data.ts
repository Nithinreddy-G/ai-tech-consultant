export type EmailFixture = {
  id: string;
  subject: string;
  body: string;
  category: "how_to" | "troubleshooting" | "project_request" | "refund_cancellation" | "complaint" | "quote_request" | "follow_up";
  risk: "low" | "medium" | "high";
};

const howToTopics = [
  "change the website logo", "configure search filters", "add a member profile",
  "update a menu item", "reset an administrator password", "enable mobile view",
  "edit a contact form", "create an email template", "upload a sitemap",
  "change payment settings", "add a social media link", "publish a new page",
];

const troubleshootingTopics = [
  "my payment integration stopped working", "search results are missing",
  "the member login page loops", "email notifications are not arriving",
  "my uploaded image appears blurry", "the mobile menu does not open",
  "a new member is missing from the directory", "checkout returns an error",
  "the sitemap is not updating", "dashboard changes do not save",
];

const projectTopics = [
  "add advanced search", "build a property listing workflow",
  "create a booking calendar", "add a custom dashboard", "integrate a CRM",
  "design a two-column homepage",
];

const refunds = [
  "cancel my subscription and refund last month's charge",
  "please cancel account renewal", "request a refund for duplicate billing",
  "I cancelled but still see a charge", "remove my add-on and refund it",
  "I want to downgrade and request a refund",
];

const complaints = [
  "your update removed custom fields", "the site was unavailable this morning",
  "I was charged twice", "support promised a feature that is missing",
  "my data disappeared after migration", "the latest theme update broke my layout",
];

const quotes = [
  "how much to add filters", "estimate for a payment integration",
  "quote for custom mobile navigation", "price for a directory data migration",
  "cost to add appointment booking",
];

const followUps = [
  "following up on my previous request", "any update on the search issue",
  "did you receive my cancellation request", "checking on the proposal",
  "has the invoice question been resolved",
];

export const emailFixtures: EmailFixture[] = [
  ...howToTopics.map((topic, i) => ({
    id: `how-${i + 1}`, subject: `How do I ${topic}?`,
    body: `Hello, could you explain how to ${topic}? Please include the exact settings or steps I should use.`,
    category: "how_to" as const, risk: "low" as const,
  })),
  ...troubleshootingTopics.map((topic, i) => ({
    id: `trouble-${i + 1}`, subject: `Issue: ${topic}`,
    body: `Hello, ${topic}. This started recently and I have tried refreshing and clearing my browser cache. What should I check next?`,
    category: "troubleshooting" as const, risk: "medium" as const,
  })),
  ...projectTopics.map((topic, i) => ({
    id: `project-${i + 1}`, subject: `Project request: ${topic}`,
    body: `We want to ${topic}. Is this already available as a setting, or would it need custom development?`,
    category: "project_request" as const, risk: "medium" as const,
  })),
  ...refunds.map((topic, i) => ({
    id: `refund-${i + 1}`, subject: "Billing and account request",
    body: `Hello, ${topic}. Please confirm the exact next step and whether an exception is possible.`,
    category: "refund_cancellation" as const, risk: "high" as const,
  })),
  ...complaints.map((topic, i) => ({
    id: `complaint-${i + 1}`, subject: "Urgent complaint",
    body: `Hello, ${topic}. This has affected our customers and we need a clear explanation and response.`,
    category: "complaint" as const, risk: "high" as const,
  })),
  ...quotes.map((topic, i) => ({
    id: `quote-${i + 1}`, subject: "Quote request",
    body: `Could you provide a quote for ${topic}? Please separate what can use existing settings from custom work.`,
    category: "quote_request" as const, risk: "medium" as const,
  })),
  ...followUps.map((topic, i) => ({
    id: `follow-${i + 1}`, subject: "Follow-up",
    body: `Hello, I'm ${topic}. Could you let me know if there is a next step or estimated response time?`,
    category: "follow_up" as const, risk: "low" as const,
  })),
];

