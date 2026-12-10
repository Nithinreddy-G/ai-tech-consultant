const fs = require("node:fs");
const path = require("node:path");

const config = {
  task1: process.env.TASK1_API_URL,
  task2: process.env.TASK2_API_URL,
  task3: process.env.TASK3_API_URL,
};

for (const [service, url] of Object.entries(config)) {
  if (!url) {
    throw new Error(`Missing deployment URL for ${service}`);
  }
  if (new URL(url).protocol !== "https:") {
    throw new Error(`${service} URL must use HTTPS`);
  }
}

const outputPath = path.resolve(__dirname, "..", "apps", "web", "config.js");
fs.writeFileSync(
  outputPath,
  `window.AI_TECH_CONSULTANT_CONFIG = ${JSON.stringify(config, null, 2)};\n`,
  "utf8",
);
console.log(`Wrote deployment API configuration to ${outputPath}`);
