// Serves the private recipes. Cloudflare Access asks for the login, and this Worker refuses
// any request that does not carry a valid token from it, so a mistake in Access exposes nothing.

let keys = null;

async function findKey(team, kid) {
  if (!keys?.some((k) => k.kid === kid)) {
    const response = await fetch(`https://${team}/cdn-cgi/access/certs`);
    if (!response.ok) throw new Error("no certificates");
    keys = (await response.json()).keys;
  }
  const jwk = keys.find((k) => k.kid === kid);
  if (!jwk) throw new Error("unknown key");
  return crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
}

const bytes = (part) => Uint8Array.from(atob(part.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const parse = (part) => JSON.parse(new TextDecoder().decode(bytes(part)));

async function isLoggedIn(token, env) {
  const [head, body, signature] = token.split(".");
  const { alg, kid } = parse(head);
  if (alg !== "RS256") return false;
  const key = await findKey(env.TEAM_DOMAIN, kid);
  const signed = new TextEncoder().encode(`${head}.${body}`);
  if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, bytes(signature), signed))) return false;
  const claims = parse(body);
  return (
    claims.iss === `https://${env.TEAM_DOMAIN}` && [claims.aud].flat().includes(env.POLICY_AUD) && claims.exp * 1000 > Date.now()
  );
}

export default {
  async fetch(request, env) {
    const token = request.headers.get("Cf-Access-Jwt-Assertion");
    const allowed = token && (await isLoggedIn(token, env).catch(() => false));
    if (!allowed) return new Response("Necesitas iniciar sesión.", { status: 403 });
    const asset = await env.ASSETS.fetch(request);
    const response = new Response(asset.body, asset);
    response.headers.set("Cache-Control", "private, no-cache");
    return response;
  },
};
