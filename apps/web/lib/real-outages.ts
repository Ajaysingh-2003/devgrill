/** Real outages (9D, ADR 027): shared wording. */

const DAY = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** "2 July 2019" from "2019-07-02". */
export function outageDate(iso: string): string {
  return DAY.format(new Date(`${iso}T00:00:00Z`));
}
