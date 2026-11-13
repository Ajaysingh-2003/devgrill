import Link from "next/link";
import { cn } from "@devgrill/ui/lib/utils";

/**
 * The one upgrade prompt (ADR 025): a quiet link to the plans page, shown only when the API
 * says Pro lifts the refusal (`upgrade`). Never the main button, never a countdown, never
 * inside a live incident, and the free alternative always comes first.
 */
export function UpgradeLink({ className }: { className?: string }) {
  return (
    <Link
      href="/plans"
      className={cn("text-label font-medium text-brand-text underline underline-offset-2", className)}
    >
      What Pro includes
    </Link>
  );
}
