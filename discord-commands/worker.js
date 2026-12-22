// ANIVO slash commands: a free Cloudflare Worker that receives Discord
// interactions and asks GitHub Actions to run the bot. No server needed.
//
// Secrets / variables (Worker settings):
//   DISCORD_PUBLIC_KEY  Discord app > General Information > Public Key
//   GITHUB_TOKEN        fine-grained token, repo Anivo-bot, Actions: Read and write
//   ALLOWED_USER_IDS    comma-separated Discord user IDs allowed to use commands
//   GITHUB_REPO         optional, default Mariam-El-Jarkas/Anivo-bot
//   SUBS_SECRET         shared password between this Worker and the GitHub Actions jobs
//   SUBS                KV namespace binding that stores the subscriber list
//
// Public commands: /subscribe and /unsubscribe (anyone). The other commands stay
// limited to ALLOWED_USER_IDS because they send to the owners.

const WORKFLOW = "anivo-command.yml";
const COMMANDS = {
  "schedule": "schedule",
  "top-anime": "top-anime",
  "top-characters": "top-characters",
};
const COOLDOWN_SECONDS = 60;
const MAX_SUBSCRIBERS = 5000;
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

async function readList(env) {
  const raw = await env.SUBS.get("subscribers");
  return raw ? JSON.parse(raw) : [];
}

// The GitHub Actions jobs read and update the list here, protected by SUBS_SECRET.
async function subscribersApi(request, env, path) {
  if (!env.SUBS_SECRET || request.headers.get("x-subs-secret") !== env.SUBS_SECRET) {
    return new Response("Forbidden", { status: 403 });
  }
  if (path === "/subscribers" && request.method === "GET") {
    return json({ ids: await readList(env) });
  }
  if (request.method === "POST" && (path === "/subscribers/add" || path === "/subscribers/remove")) {
    const id = String((await request.json()).id || "");
    if (!/^[0-9]{5,25}$/.test(id)) return new Response("Bad id", { status: 400 });
    let ids = await readList(env);
    ids = ids.filter((v) => v !== id);
    if (path === "/subscribers/add") ids.push(id);
    await env.SUBS.put("subscribers", JSON.stringify(ids));
    return json({ ok: true });
  }
  return new Response("Not found", { status: 404 });
}

async function dispatch(env, inputs) {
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
      body: JSON.stringify({ ref: "main", inputs }),
    },
  );
  return response.status === 204;
}

export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path.startsWith("/subscribers")) return subscribersApi(request, env, path);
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
    const name = interaction.data.name;

    if (name === "subscribe" || name === "unsubscribe") {
      if (!user.id) return reply("تعذّر التعرف عليك.");
      try {
        if (await env.SUBS.get(`cd:${user.id}`)) return reply("انتظر دقيقة ثم أعد المحاولة.");
        await env.SUBS.put(`cd:${user.id}`, "1", { expirationTtl: COOLDOWN_SECONDS });
        const ids = await readList(env);
        if (name === "unsubscribe") {
          await env.SUBS.put("subscribers", JSON.stringify(ids.filter((v) => v !== user.id)));
          return reply("تم إيقاف الاشتراك. لن تصلك رسائل بعد الآن. يمكنك العودة بكتابة /subscribe");
        }
        if (ids.includes(user.id)) return reply("أنت مشترك بالفعل. 🌸");
        if (ids.length >= MAX_SUBSCRIBERS) return reply("عذراً، الاشتراك ممتلئ حالياً.");
      } catch (_) {
        return reply("الخدمة مشغولة الآن، حاول بعد قليل.");
      }
      const started = await dispatch(env, { command: "subscribe", user: user.id, token: interaction.token });
      if (!started) return reply("تعذّر تفعيل الاشتراك حالياً، حاول بعد قليل.");
      return reply("⏳ جارٍ تفعيل اشتراكك…");
    }

    const allowed = (env.ALLOWED_USER_IDS || "").split(",").map((v) => v.trim()).filter(Boolean);
    if (!allowed.includes(user.id)) return reply("هذا الأمر غير متاح لك.");

    const command = COMMANDS[name];
    if (!command) return reply("أمر غير معروف.");

    const dayOption = (interaction.data.options || []).find((o) => o.name === "day");
    const day = dayOption && DAYS.includes(dayOption.value) ? dayOption.value : "";

    if (!(await dispatch(env, { command, day }))) {
      return reply("تعذّر تشغيل الأمر. تحقق من التوكن.");
    }
    return reply("⏳ جارٍ التحضير… سيصلك الناتج في الرسائل الخاصة خلال دقيقة تقريباً.");
  },

  // Cloudflare cron triggers (every 5 and 10 minutes) start the bot, because
  // GitHub's own schedule is unreliable on free repositories.
  async scheduled(event, env) {
    const file = event.cron === "*/10 * * * *" ? "episode-check.yml" : "scheduled-check.yml";
    const repo = env.GITHUB_REPO || "Mariam-El-Jarkas/Anivo-bot";
    await fetch(`https://api.github.com/repos/${repo}/actions/workflows/${file}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "anivo-commands-worker",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: "main" }),
    });
  },
};
