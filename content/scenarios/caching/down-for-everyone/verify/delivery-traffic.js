// Shoppers' product pages asking for the delivery charges, at a fixed rate whatever is stuck
// (an open model). Only the delivery charges: during a database outage an uncached product
// page fails whatever the config verifier does. Same summary line as shop.js.
import http from "k6/http";
import { check } from "k6";
import { handleSummary } from "../load/shop.js";

export { handleSummary };

const target = __ENV.TARGET || "http://api:8000";

export const options = {
  scenarios: {
    open: {
      executor: "constant-arrival-rate",
      rate: Number(__ENV.RATE || 80),
      timeUnit: "1s",
      duration: __ENV.DURATION || "40s",
      preAllocatedVUs: 50,
      maxVUs: 300,
    },
  },
  summaryTrendStats: ["avg", "p(50)", "p(95)", "p(99)", "max"],
};

export default function () {
  const res = http.get(`${target}/delivery`, { tags: { name: "delivery" }, timeout: "5s" });
  check(res, { "delivery 200": (r) => r.status === 200 });
}
