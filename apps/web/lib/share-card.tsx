import { ImageResponse } from "next/og";
import type { QuickfireShareOut, ShareCardOut } from "@devgrill/api-client";
import { BRAND } from "@devgrill/config/brand";
import { sevNumber } from "./format";
import { shareHeading, stopwatch } from "./share";

export type CardTheme = "light" | "dark";
export const CARD_SIZE = { width: 1200, height: 630 };

/**
 * Hex values: OG renderers need plain colours. They mirror the design tokens in each theme
 * (canvas, text, text-muted, brand-text, and the sev1–sev4 fg/bg pairs); every text pair is
 * well above 7:1 in both.
 */
const PALETTE = {
  light: {
    canvas: "#fcfaf6",
    text: "#221f1b",
    muted: "#5f5c57",
    brand: "#00768c",
    sev: {
      1: { fg: "#a2292a", bg: "#f5eae9" },
      2: { fg: "#894820", bg: "#f5eae5" },
      3: { fg: "#5a4116", bg: "#f5ebdd" },
      4: { fg: "#156874", bg: "#dbf2f6" },
    },
  },
  dark: {
    canvas: "#171412",
    text: "#f9f6f3",
    muted: "#c9c5bf",
    brand: "#3adcf4",
    sev: {
      1: { fg: "#f6b2ac", bg: "#351311" },
      2: { fg: "#f5b592", bg: "#2d1a0f" },
      3: { fg: "#f5ba57", bg: "#271e0f" },
      4: { fg: "#3adcf4", bg: "#0f2326" },
    },
  },
} as const;

/** Severity as four diamonds, filled by how hard it is (the SevGlyph, drawn for Satori). */
function Diamonds({ sev, color }: { sev: 1 | 2 | 3 | 4; color: string }) {
  return (
    <div style={{ display: "flex", gap: 10 }}>
      {[0, 1, 2, 3].map((i) => (
        <div
          key={i}
          style={{
            width: 22,
            height: 22,
            transform: "rotate(45deg)",
            background: i < 5 - sev ? color : "transparent",
            border: `3px solid ${color}`,
            opacity: i < 5 - sev ? 1 : 0.55,
          }}
        />
      ))}
    </div>
  );
}

/** The spoiler-free result card: title, severity, time and hints, never what broke. */
export function shareCardImage(
  card: ShareCardOut,
  theme: CardTheme,
  init?: { headers?: Record<string, string> },
): ImageResponse {
  const C = PALETTE[theme];
  const sev = sevNumber(card.difficulty);
  const hints =
    card.hints_used === 0 ? "No hints" : `${card.hints_used} hint${card.hints_used === 1 ? "" : "s"}`;
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: 72,
        background: C.canvas,
        color: C.text,
        fontFamily: "sans-serif",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 30 }}>
        <div style={{ fontWeight: 700 }}>{BRAND.name}</div>
        <div style={{ color: C.muted }}>{card.daily_on ? shareHeading(card) : "Incident drill"}</div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 20,
            alignSelf: "flex-start",
            padding: "14px 22px",
            borderRadius: 10,
            background: C.sev[sev].bg,
            color: C.sev[sev].fg,
            fontSize: 36,
            fontWeight: 700,
          }}
        >
          <Diamonds sev={sev} color={C.sev[sev].fg} />
          {`SEV${sev}`}
        </div>
        <div style={{ fontSize: 68, fontWeight: 800, lineHeight: 1.05, letterSpacing: -2, maxWidth: 1000 }}>
          {card.scenario_title}
        </div>
      </div>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between" }}>
        <div style={{ display: "flex", gap: 56 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ fontSize: 26, color: C.muted }}>Fixed in</div>
            <div style={{ fontSize: 64, fontWeight: 800, fontFamily: "monospace" }}>
              {stopwatch(card.resolved_in_s)}
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ fontSize: 26, color: C.muted }}>Help</div>
            <div style={{ fontSize: 64, fontWeight: 800 }}>{hints}</div>
          </div>
        </div>
        <div style={{ fontSize: 26, color: C.brand, fontWeight: 700 }}>No spoilers. Can you beat it?</div>
      </div>
      <div
        style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 10, background: C.sev[sev].fg }}
      />
    </div>,
    { ...CARD_SIZE, headers: init?.headers },
  );
}

/** Volt and its text colour (the Arcade accent; the same in both themes). */
const VOLT = { bg: "#b0d753", fg: "#221f1b" };

/** A Quick Fire result: the score, how many right, the length and the track. Never the cards. */
export function quickfireCardImage(
  run: QuickfireShareOut,
  theme: CardTheme,
  init?: { headers?: Record<string, string> },
): ImageResponse {
  const C = PALETTE[theme];
  const length = run.length === "5m" ? "5 minutes" : "3 minutes";
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: 72,
        background: C.canvas,
        color: C.text,
        fontFamily: "sans-serif",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 30 }}>
        <div style={{ fontWeight: 700 }}>{BRAND.name}</div>
        <div
          style={{
            display: "flex",
            padding: "10px 20px",
            borderRadius: 8,
            border: `4px solid ${VOLT.fg}`,
            background: VOLT.bg,
            color: VOLT.fg,
            fontWeight: 800,
          }}
        >
          Quick Fire
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 24 }}>
          <div style={{ fontSize: 168, fontWeight: 800, lineHeight: 1, letterSpacing: -6 }}>
            {new Intl.NumberFormat("en-IN").format(run.points)}
          </div>
          <div style={{ fontSize: 56, fontWeight: 700, color: C.muted }}>points</div>
        </div>
        <div style={{ fontSize: 44, fontWeight: 600 }}>
          {`${run.right} right in ${length}${run.track_title ? `, ${run.track_title}` : ", every track"}`}
        </div>
      </div>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between" }}>
        <div style={{ fontSize: 30, color: C.muted }}>
          {run.best_streak >= 2 ? `${run.best_streak} in a row at best` : "Read the evidence, name the cause"}
        </div>
        <div style={{ fontSize: 30, color: C.brand, fontWeight: 700 }}>Can you beat it?</div>
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 14, background: VOLT.bg }} />
    </div>,
    { ...CARD_SIZE, headers: init?.headers },
  );
}
