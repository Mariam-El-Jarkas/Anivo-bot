// Registers the slash commands with Discord. Run by the "ANIVO - Register Discord commands"
// workflow (uses the DISCORD_BOT_TOKEN secret), or locally:
//   DISCORD_APP_ID=... DISCORD_BOT_TOKEN=... node register-commands.mjs
const { DISCORD_APP_ID, DISCORD_BOT_TOKEN } = process.env;
if (!DISCORD_APP_ID || !DISCORD_BOT_TOKEN) {
  console.error("Set DISCORD_APP_ID and DISCORD_BOT_TOKEN first.");
  process.exit(1);
}

const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const commands = [
  {
    name: "schedule",
    description: "Anime release schedule for the week (or one day)",
    options: [{
      type: 3, name: "day", description: "One day only (optional)", required: false,
      choices: days.map((d) => ({ name: d, value: d })),
    }],
  },
  { name: "top-anime", description: "Top 10 anime this week" },
  { name: "top-characters", description: "Top male and female characters this week" },
  { name: "subscribe", description: "Get ANIVO anime news and new episodes in your DMs" },
  { name: "unsubscribe", description: "Stop receiving ANIVO messages" },
].map((c) => ({ ...c, integration_types: [0, 1], contexts: [0, 1, 2] }));

const response = await fetch(`https://discord.com/api/v10/applications/${DISCORD_APP_ID}/commands`, {
  method: "PUT",
  headers: { Authorization: `Bot ${DISCORD_BOT_TOKEN}`, "Content-Type": "application/json" },
  body: JSON.stringify(commands),
});
console.log(response.status, await response.text());
if (!response.ok) process.exit(1);
