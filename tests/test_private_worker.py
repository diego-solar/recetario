"""The private Worker must refuse every request without a valid login token. It runs here inside Chromium."""

import pytest
from playwright.sync_api import sync_playwright
from serve import serving

from recetario.paths import ROOT

SETUP = """async () => {
  const worker = (await import("/private.js")).default;
  const algorithm = { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" };
  const real = await crypto.subtle.generateKey(algorithm, true, ["sign", "verify"]);
  const other = await crypto.subtle.generateKey(algorithm, true, ["sign", "verify"]);
  const jwk = { ...(await crypto.subtle.exportKey("jwk", real.publicKey)), kid: "k1" };
  window.fetch = async (url) => {
    if (url !== "https://team.example/cdn-cgi/access/certs") throw new Error(url);
    return Response.json({ keys: [jwk] });
  };
  const encode = (data) => btoa(String.fromCharCode(...new Uint8Array(data))).replace(/\\+/g, "-").replace(/\\//g, "_").replace(/=/g, "");
  const text = (value) => encode(new TextEncoder().encode(JSON.stringify(value)));
  const claims = { iss: "https://team.example", aud: ["app"], exp: Date.now() / 1000 + 60 };
  window.token = async (changes = {}, head = {}, signer = real) => {
    const signed = `${text({ alg: "RS256", kid: "k1", ...head })}.${text({ ...claims, ...changes })}`;
    return `${signed}.${encode(await crypto.subtle.sign("RSASSA-PKCS1-v1_5", signer.privateKey, new TextEncoder().encode(signed)))}`;
  };
  window.stranger = other;
  window.text = text;
  window.ask = async (token) => {
    let served = false;
    const env = {
      TEAM_DOMAIN: "team.example", POLICY_AUD: "app",
      ASSETS: { fetch: async () => { served = true; return new Response("recetas"); } },
    };
    const headers = token === null ? {} : { "Cf-Access-Jwt-Assertion": token };
    const response = await worker.fetch(new Request("https://private.example/data.json", { headers }), env);
    return [response.status, served];
  };
}"""


@pytest.fixture(scope="module")
def page():
    with serving(ROOT / "worker") as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(f"{url}/private.js")
        page.evaluate(SETUP)
        yield page
        browser.close()


def test_a_valid_login_gets_the_recipes(page):
    assert page.evaluate("token().then(ask)") == [200, True]


@pytest.mark.parametrize(
    "request_token",
    [
        "null",
        "''",
        "'not.a.token'",
        "await token({ exp: Date.now() / 1000 - 1 })",
        "await token({ aud: ['another app'] })",
        "await token({ iss: 'https://evil.example' })",
        "await token({}, {}, stranger)",
        "await token({}, { kid: 'unknown' })",
        "text({ alg: 'none', kid: 'k1' }) + '.' + (await token()).split('.')[1] + '.'",
    ],
)
def test_any_other_request_is_refused_before_reading_a_file(page, request_token):
    assert page.evaluate(f"async () => ask({request_token})") == [403, False]
