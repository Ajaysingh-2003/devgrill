// ShopKart traffic shape, for play ("the sale") and for the verifier's replay.
// Env: TARGET (base URL), VUS, DURATION, HOT_KEYS (comma list of product ids that get most
// of the reads, like a sale landing page), SEARCH_TERMS (comma list of search queries, picked
// at random; repeat one to weight it), PRICE_UPDATE_RATE (share of iterations that also
// reprice a hot product, like a pricing job; default 0), ALSO_BOUGHT (1: product pages also load
// the "customers also bought" box, as the storefront does), DEALS_RATE (share of iterations
// that open the sale landing page first; default 0), SEARCH_RANDOM (1: shoppers type their own
// searches, "trail kettle 17", instead of SEARCH_TERMS: almost every query is new), SESSIONS (1:
// shoppers sign in, and every page asks who is signed in, as the storefront header does),
// ORDER_SHARE (share of iterations that place an order; default 0.05), CHECKOUT_PAGE (1: after
// placing an order, the shopper lands on its order page, as the storefront does), ORDER_PAGES (1:
// one visit in ten first opens the page of an order placed at least 3 seconds earlier), LIKES (1:
// product pages also load their like button, and one view in twenty likes the product), CART_SHARE
// (share of iterations that also sync the shopper's cart, as the storefront does on every change;
// default 0), BIG_CART_SHARE (share of those syncs that are bulk carts: shops restocking, with
// BIG_CART_ITEMS lines each; default 0), RATE (iterations per second: an
// open model, where a slow system queues shoppers instead of slowing them down; default off,
// VUS shoppers in a loop), P99_MS and ERROR_RATE (thresholds).
import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";

const target = __ENV.TARGET || "http://api:8000";
const hot = (__ENV.HOT_KEYS || "1042,1043,2210,77,9001").split(",").map(Number);
const searchTerms = (__ENV.SEARCH_TERMS || "Trail").split(",").map((s) => s.trim());
const priceUpdateRate = Number(__ENV.PRICE_UPDATE_RATE || 0);
const alsoBought = __ENV.ALSO_BOUGHT === "1";
const dealsRate = Number(__ENV.DEALS_RATE || 0);
const searchRandom = __ENV.SEARCH_RANDOM === "1";
const sessions = __ENV.SESSIONS === "1";
const orderShare = Number(__ENV.ORDER_SHARE || 0.05);
const checkoutPage = __ENV.CHECKOUT_PAGE === "1";
const orderPages = __ENV.ORDER_PAGES === "1";
const likes = __ENV.LIKES === "1";
const cartShare = Number(__ENV.CART_SHARE || 0);
// DELIVERY (1: product pages also load the delivery charges, as the storefront does).
const delivery = __ENV.DELIVERY === "1";
const bigCartShare = Number(__ENV.BIG_CART_SHARE || 0);
const bigCartItems = Number(__ENV.BIG_CART_ITEMS || 30);
const rate = Number(__ENV.RATE || 0);
const vus = Number(__ENV.VUS || 20);
const duration = __ENV.DURATION || "3m";
const p99 = Number(__ENV.P99_MS || 500);
const errorRate = Number(__ENV.ERROR_RATE || 0.01);

export const options = {
  ...(rate
    ? {
        scenarios: {
          shoppers: {
            executor: "constant-arrival-rate",
            rate,
            timeUnit: "1s",
            duration,
            preAllocatedVUs: vus,
            maxVUs: 500,
          },
        },
      }
    : { vus, duration }),
  thresholds: {
    http_req_duration: [`p(99)<${p99}`],
    http_req_failed: [`rate<${errorRate}`],
  },
  summaryTrendStats: ["avg", "p(50)", "p(95)", "p(99)", "max"],
};

const productLatency = new Trend("product_latency", true);
const productFailed = new Rate("product_failed");
// Signed-in page views that found the shopper signed out (or unable to sign in).
const signedOut = new Rate("signed_out");

const ADJECTIVES = ["trail", "urban", "studio", "classic", "pro", "lite", "max", "mini"];
const NOUNS = [
  "backpack",
  "headphones",
  "kettle",
  "sneakers",
  "jacket",
  "lamp",
  "blender",
  "notebook",
  "charger",
  "tent",
];
// This VU's recent orders (ORDER_PAGES): shoppers come back to check on them.
const placed = [];
const any = (list) => list[Math.floor(Math.random() * list.length)];

// This VU's shoppers: VU k plays users k, k + vus, k + 2 * vus, ... (2,000 users in all), one
// visit at a time, and keeps each one's session token between visits.
const tokens = {};
function shopper() {
  const pool = Math.max(1, Math.floor(2000 / vus));
  return ((__VU - 1) % vus) + 1 + vus * Math.floor(Math.random() * pool);
}

function signedInVisit() {
  const user = shopper();
  let token = tokens[user];
  if (!token) {
    const res = http.post(`${target}/sessions`, JSON.stringify({ user_id: user }), {
      headers: { "Content-Type": "application/json" },
      tags: { name: "sign_in" },
    });
    check(res, { "signed in": (r) => r.status === 201 });
    token = res.status === 201 ? res.json("token") : null;
    if (!token) {
      signedOut.add(true);
      return;
    }
    tokens[user] = token;
  }
  // A 401 is an answer, not a failure: the shopper is signed out and signs in next visit.
  const me = http.get(`${target}/me`, {
    headers: { Authorization: `Bearer ${token}` },
    tags: { name: "me" },
    responseCallback: http.expectedStatuses(200, 401),
  });
  signedOut.add(me.status === 401);
  if (me.status === 401) delete tokens[user];
}

const SIZES = ["UK 7", "UK 8", "UK 9", "UK 10", "M", "L", "XL", "One size"];
const COLOURS = ["trail-green", "slate", "sand", "night-blue", "rust", "chalk"];

// The storefront saves the cart on every change. Most carts hold a few things; a shop
// restocking sends a bulk cart of bigCartItems lines.
function syncCart() {
  const big = Math.random() < bigCartShare;
  const lines = big ? bigCartItems : 1 + Math.floor(Math.random() * 4);
  const items = [];
  for (let i = 0; i < lines; i++) {
    items.push({
      product_id: pick(),
      quantity: big ? 2 + Math.floor(Math.random() * 20) : 1,
      size: any(SIZES),
      colour: any(COLOURS),
    });
  }
  const res = http.post(
    `${target}/carts`,
    JSON.stringify({ user_id: 1 + Math.floor(Math.random() * 2000), items }),
    {
      headers: { "Content-Type": "application/json" },
      tags: { name: big ? "cart_bulk" : "cart" },
    },
  );
  check(res, { "cart 204": (r) => r.status === 204 });
}

function pick() {
  // 80% of reads go to the hot products, the rest spread over the catalogue.
  if (Math.random() < 0.8) return hot[Math.floor(Math.random() * hot.length)];
  return 1 + Math.floor(Math.random() * 18402);
}

export default function () {
  if (priceUpdateRate > 0 && Math.random() < priceUpdateRate) {
    const id = hot[Math.floor(Math.random() * hot.length)];
    http.put(
      `${target}/products/${id}/price`,
      JSON.stringify({ price_cents: 999 + Math.floor(Math.random() * 9000) }),
      { headers: { "Content-Type": "application/json" }, tags: { name: "price" } },
    );
  }
  if (dealsRate > 0 && Math.random() < dealsRate) {
    const res = http.get(`${target}/deals`, { tags: { name: "deals" } });
    check(res, { "deals 200": (r) => r.status === 200 });
  }
  if (sessions) signedInVisit();
  if (orderPages && Math.random() < 0.1) {
    const ready = placed.filter((o) => o.at < Date.now() - 3000);
    if (ready.length) {
      const order = any(ready);
      const page = http.get(`${target}/users/${order.user}/orders/${order.id}`, {
        tags: { name: "order_page" },
      });
      check(page, { "order page 200": (r) => r.status === 200 });
    }
  }
  if (cartShare > 0 && Math.random() < cartShare) syncCart();
  const roll = Math.random();
  if (roll < 0.9 - orderShare) {
    const id = pick();
    const res = http.get(`${target}/products/${id}`, { tags: { name: "product" } });
    productLatency.add(res.timings.duration);
    productFailed.add(res.status !== 200);
    check(res, { "product 200": (r) => r.status === 200 });
    if (delivery) {
      const charges = http.get(`${target}/delivery`, { tags: { name: "delivery" } });
      check(charges, { "delivery 200": (r) => r.status === 200 });
    }
    if (likes) {
      const user = 1 + Math.floor(Math.random() * 2000);
      const heart = http.get(`${target}/products/${id}/likes?user_id=${user}`, {
        tags: { name: "likes" },
      });
      check(heart, { "likes 200": (r) => r.status === 200 });
      if (Math.random() < 0.05) {
        http.post(`${target}/products/${id}/likes`, JSON.stringify({ user_id: user }), {
          headers: { "Content-Type": "application/json" },
          tags: { name: "like" },
        });
      }
    }
    if (alsoBought) {
      const user = 1 + Math.floor(Math.random() * 2000);
      const box = http.get(`${target}/products/${id}/also-bought?user_id=${user}`, {
        tags: { name: "also_bought" },
      });
      check(box, { "also bought 200": (r) => r.status === 200 });
    }
  } else if (roll < 1 - orderShare) {
    const term = searchRandom
      ? `${any(ADJECTIVES)} ${any(NOUNS)} ${1 + Math.floor(Math.random() * 230)}`
      : searchTerms[Math.floor(Math.random() * searchTerms.length)];
    const res = http.get(`${target}/products?q=${encodeURIComponent(term)}&limit=10`, {
      tags: { name: "search" },
    });
    check(res, { "search 200": (r) => r.status === 200 });
  } else {
    const user = 1 + Math.floor(Math.random() * 2000);
    const res = http.post(
      `${target}/orders`,
      JSON.stringify({ user_id: user, product_id: pick(), quantity: 1 }),
      { headers: { "Content-Type": "application/json" }, tags: { name: "order" } },
    );
    check(res, { "order 201": (r) => r.status === 201 });
    if (orderPages && res.status === 201) {
      placed.push({ user, id: res.json("id"), at: Date.now() });
      if (placed.length > 20) placed.shift();
    }
    if (checkoutPage && res.status === 201) {
      const page = http.get(`${target}/users/${user}/orders/${res.json("id")}`, {
        tags: { name: "order_page" },
      });
      check(page, { "order page 200": (r) => r.status === 200 });
    }
  }
  sleep(0.05);
}

export function handleSummary(data) {
  // One JSON line the verifier parses (k6's own summary goes to stdout as well).
  const metric = (name) => data.metrics[name] || {};
  const out = {
    p99_ms: metric("http_req_duration").values?.["p(99)"] ?? null,
    p95_ms: metric("http_req_duration").values?.["p(95)"] ?? null,
    error_rate: metric("http_req_failed").values?.rate ?? null,
    // Product pages alone (the path most shoppers are on).
    product_p99_ms: metric("product_latency").values?.["p(99)"] ?? null,
    product_error_rate: metric("product_failed").values?.rate ?? null,
    shoppers_signed_out: metric("signed_out").values?.rate ?? null,
    requests: metric("http_reqs").values?.count ?? 0,
    thresholds_passed: Object.values(data.metrics).every(
      (m) => !m.thresholds || Object.values(m.thresholds).every((t) => t.ok),
    ),
  };
  return { stdout: JSON.stringify(out) + "\n" };
}
