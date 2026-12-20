import { api } from "@algo-trader/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { QueryState, errorMessage } from "../components/QueryState";
import { Button, Page, Section } from "../components/ui";
import { clockText } from "../format";

/** 3:00 pm to 3:25 pm in 5-minute steps. */
export const TIMES = ["15:00", "15:05", "15:10", "15:15", "15:20", "15:25"] as const;

export default function TradingSettingsPage() {
  const settings = useQuery({ queryKey: ["trading-settings"], queryFn: api.getTradingSettings });
  return (
    <Page title="Trading settings" subtitle="How the practice broker behaves.">
      <QueryState query={settings}>{(s) => <SquareOffForm saved={s.squareoff_at} />}</QueryState>
    </Page>
  );
}

function SquareOffForm({ saved }: { saved: string }) {
  const client = useQueryClient();
  const [value, setValue] = useState(saved);
  const save = useMutation({
    mutationFn: () => api.putTradingSettings({ squareoff_at: value }),
    onSuccess: (s) => client.setQueryData(["trading-settings"], s),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };
  return (
    <Section title="Intraday square-off">
      <form onSubmit={submit} className="space-y-3">
        <label className="flex max-w-xs flex-col gap-1 text-xs text-mist">
          Square-off time
          <select
            value={value}
            onChange={(e) => setValue(e.target.value)}
            className="min-h-11 rounded-md border border-rule bg-slate px-3 text-sm text-paper"
          >
            {TIMES.map((t) => (
              <option key={t} value={t}>
                {clockText(t)}
              </option>
            ))}
          </select>
        </label>
        <p className="text-sm text-mist">
          At this time the app sells your intraday shares and cancels waiting intraday orders.
        </p>
        <Button type="submit" disabled={save.isPending}>
          Save
        </Button>
        {save.isSuccess ? (
          <p role="status" className="text-sm">
            Saved. Intraday shares will sell at {clockText(save.data.squareoff_at)}.
          </p>
        ) : null}
        {save.isError ? (
          <p role="alert" className="text-sm text-loss">
            {errorMessage(save.error)}
          </p>
        ) : null}
      </form>
    </Section>
  );
}
