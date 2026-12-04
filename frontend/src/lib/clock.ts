/**
 * The time of Mataró, the company's depot: the clock of the whole application (as the backend's
 * app/core/clock.py). Europe/Madrid, with the change to summer time (CEST, last Sunday of March) and back to
 * winter time (CET, last Sunday of October) taken from the browser's time zone database, whatever the time
 * zone of the computer running the interface.
 *
 * The API exchanges naive ISO date-times (2026-11-14T08:00:00) that are Mataró local times; the interface
 * formats them as they are (i18n formats them "as UTC" so no shift is applied).
 */
import { useEffect, useState } from 'react';

export const MATARO_TIME_ZONE = 'Europe/Madrid';

const parts = new Intl.DateTimeFormat('en-GB', {
  timeZone: MATARO_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
  timeZoneName: 'short',
});

export interface MataroTime {
  /** Naive ISO date-time, as the API exchanges them: 2026-12-04T12:30:05. */
  iso: string;
  /** 2026-12-04 */
  date: string;
  /** CET in winter, CEST in summer. */
  zone: string;
}

export function mataroTime(at: Date = new Date()): MataroTime {
  const p = Object.fromEntries(parts.formatToParts(at).map((part) => [part.type, part.value]));
  const date = `${p.year}-${p.month}-${p.day}`;
  // en-GB names the zone "CET"/"CEST"; some engines give "GMT+1"/"GMT+2": normalize those.
  const zone = p.timeZoneName === 'GMT+2' ? 'CEST' : p.timeZoneName === 'GMT+1' ? 'CET' : p.timeZoneName;
  return { iso: `${date}T${p.hour}:${p.minute}:${p.second}`, date, zone };
}

/** A naive ISO date or date-time as milliseconds on the "naive as UTC" scale the solver port uses. */
export function naiveMs(iso: string): number {
  return Date.parse(iso.length === 10 ? `${iso}T00:00:00Z` : `${iso.slice(0, 19)}Z`);
}

/** Days between two naive ISO dates (b - a). */
export function daysBetween(a: string, b: string): number {
  return Math.round((naiveMs(b) - naiveMs(a)) / 86_400_000);
}

/** The current Mataró time, refreshed every `everyMs` (default every second). */
export function useMataroClock(everyMs = 1000): MataroTime {
  const [now, setNow] = useState(() => mataroTime());
  useEffect(() => {
    const id = window.setInterval(() => setNow(mataroTime()), everyMs);
    return () => window.clearInterval(id);
  }, [everyMs]);
  return now;
}
