// ANIVO slash commands: a free Cloudflare Worker that receives Discord
// interactions and asks GitHub Actions to run the bot. No server needed.
//
// Secrets / variables (Worker settings):
//   DISCORD_PUBLIC_KEY  Discord app > General Information > Public Key
//   GITHUB_TOKEN        fine-grained token, repo Anivo-bot, Actions: Read and write
//   ALLOWED_USER_IDS    comma-separated Discord user IDs allowed to use commands
//   GITHUB_REPO         optional, default Mariam-El-Jarkas/Anivo-bot

const WORKFLOW = "anivo-command.yml";
const COMMANDS = {
  "schedule": "schedule",
  "top-anime": "top-anime",
  "top-characters": "top-characters",
};
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

const json = (data) =>
  new Response(JSON.stringify(data), { headers: { "content-type": "application/json" } });
const reply = (content) => json({ type: 4, data: { content, flags: 64 } });

function hexToBytes(hex) {
  const bytes = new Uint8Array(hex.length / 2);
  for (let i = 0; i < bytes.length; i++) bytes[i] = parseInt(hex.substr(i * 2, 2), 16);
  return bytes;
}

async function verify(publicKey, signature, message) {
  const data = new TextEncoder().encode(message);
  for (const name of ["Ed25519", "NODE-ED25519"]) {
    try {
      const algorithm = name === "Ed25519" ? { name } : { name, namedCurve: "NODE-ED25519" };
      const key = await crypto.subtle.importKey("raw", hexToBytes(publicKey), algorithm, false, ["verify"]);
      return await crypto.subtle.verify(name, key, hexToBytes(signature), data);
    } catch (_) { /* try next algorithm name */ }
  }
  return false;
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("ANIVO commands worker is running.");

    const signature = request.headers.get("x-signature-ed25519");
    const timestamp = request.headers.get("x-signature-timestamp");
    const body = await request.text();
    if (!signature || !timestamp || !(await verify(env.DISCORD_PUBLIC_KEY, signature, timestamp + body))) {
      return new Response("Invalid request signature", { status: 401 });
    }

    const interaction = JSON.parse(body);
    if (interaction.type === 1) return json({ type: 1 }); // Discord PING

    if (interaction.type !== 2) return reply("Unsupported interaction.");

    const user = (interaction.member && interaction.member.user) || interaction.user || {};
    const allowed = (env.ALLOWED_USER_IDS || "").split(",").map((v) => v.trim()).filter(Boolean);
    if (!allowed.includes(user.id)) return reply("هذا الأمر غير متاح لك.");

    const command = COMMANDS[interaction.data.name];
    if (!command) return reply("أمر غير معروف.");

    const dayOption = (interaction.data.options || []).find((o) => o.name === "day");
    const day = dayOption && DAYS.includes(dayOption.value) ? dayOption.value : "";

    const repo = env.GITHUB_REPO || "Mariam-El-Jarkas/Anivo-bot";
    const response = await fetch(
      `https://api.github.com/repos/${repo}/actions/workflows/${WORKFLOW}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GITHUB_TOKEN}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "anivo-commands-worker",
          "X-GitHub-Api-Version": "2022-11-28",
        },
        body: JSON.stringify({ ref: "main", inputs: { command, day } }),
      },
    );
    if (response.status !== 204) {
      return reply(`تعذّر تشغيل الأمر (GitHub ${response.status}). تحقق من التوكن.`);
    }
    return reply("⏳ جارٍ التحضير… سيصلك الناتج في الرسائل الخاصة خلال دقيقة تقريباً.");
  },
};
