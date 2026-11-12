// API latency with players on every live sandbox (scripts/capacity.py runs it in Docker, on the
// stack's network). Each virtual user is a player in one of the live sessions, paced like the
// workspace: the page loads once, then the player checks state every few seconds, opens files,
// talks to the team now and then, and the activity ping goes at most once a minute
// (components/workspace/activity.ts). Every VU is its own client (X-Forwarded-For).
// Budgets (PLAN §13): reads p95 < 150 ms, writes p95 < 400 ms.
import http from "k6/http";
import { check, sleep } from "k6";

const API = __ENV.API || "http://api:8000";
const SESSIONS = JSON.parse(open("/capacity/sessions.json"));

export const options = {
  // Players arrive over 30 s (they don't all open the page in the same instant), then stay.
  stages: [
    { duration: "30s", target: Number(__ENV.VUS || 50) },
    { duration: __ENV.DURATION || "90s", target: Number(__ENV.VUS || 50) },
  ],
  thresholds: {
    "http_req_duration{kind:read}": ["p(95)<150"],
    "http_req_duration{kind:write}": ["p(95)<400"],
    http_req_failed: ["rate<0.01"],
    // Per endpoint, only so the summary breaks the numbers down (no budget of their own).
    ...Object.fromEntries(
      ["library", "workspace", "attempt", "files", "message", "touch"].map((n) => [
        `http_req_duration{name:${n}}`,
        ["p(95)<600000"],
      ]),
    ),
  },
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
};

// Per VU (k6 gives each its own copy of module state).
let loaded = false;
let lastTouch = 0;

function client() {
  const s = SESSIONS[(__VU - 1) % SESSIONS.length];
  const ip = `198.18.${Math.floor(__VU / 250)}.${__VU % 250}`;
  return {
    s,
    headers: { "x-guest-token": s.token, "x-forwarded-for": ip, "content-type": "application/json" },
  };
}

function opts(headers, kind, name) {
  return { headers, tags: { kind, name } };
}

export default function () {
  const { s, headers } = client();
  const base = `${API}/v1/attempts/${s.id}`;
  if (!loaded) {
    // Opening the workspace page.
    check(http.get(`${API}/v1/scenarios`, opts(headers, "read", "library")), {
      library: (r) => r.status === 200,
    });
    check(http.get(`${base}/workspace`, opts(headers, "read", "workspace")), {
      workspace: (r) => r.status === 200,
    });
    loaded = true;
  }
  check(http.get(base, opts(headers, "read", "attempt")), { attempt: (r) => r.status === 200 });
  if (Math.random() < 0.3) {
    check(http.get(`${base}/files?service=api`, opts(headers, "read", "files")), {
      files: (r) => r.status < 500,
    });
  }
  if (Math.random() < 0.1) {
    const text = JSON.stringify({ text: "Checking the cache hit rate before I touch anything." });
    check(http.post(`${base}/messages`, text, opts(headers, "write", "message")), {
      message: (r) => r.status < 300,
    });
  }
  if (Date.now() - lastTouch > 60_000) {
    check(http.post(`${base}/touch`, null, opts(headers, "write", "touch")), {
      touch: (r) => r.status < 300,
    });
    lastTouch = Date.now();
  }
  sleep(5 + Math.random() * 5);
}
