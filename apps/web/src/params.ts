// A strategy's params form, built from its JSON Schema (pydantic's model_json_schema()).

export type Field = {
  name: string;
  title: string;
  min?: number;
  max?: number;
  step: string;
};

type Prop = { title?: unknown; type?: unknown; minimum?: unknown; maximum?: unknown };

const asNumber = (v: unknown) => (typeof v === "number" ? v : undefined);

/** Number fields in schema order. Integers step by 1; fractions up to 1 (weights) by 0.01. */
export function fieldsOf(schema: Record<string, unknown>): Field[] {
  const props = (schema.properties ?? {}) as Record<string, Prop>;
  return Object.entries(props).map(([name, p]) => {
    const max = asNumber(p.maximum);
    const step = p.type === "integer" ? "1" : max !== undefined && max <= 1 ? "0.01" : "0.1";
    return {
      name,
      title: typeof p.title === "string" ? p.title : name,
      min: asNumber(p.minimum),
      max,
      step,
    };
  });
}

export type Values = Record<string, string>;

export function valuesOf(defaults: Record<string, unknown>): Values {
  return Object.fromEntries(Object.entries(defaults).map(([k, v]) => [k, String(v)]));
}

/** "{rsi_min}" → the form's current value; a blank field shows its default. */
export function fillRule(rule: string, values: Values, defaults: Values): string {
  return rule.replace(/\{(\w+)\}/g, (match, name: string) => {
    const v = values[name]?.trim();
    return v ? v : (defaults[name] ?? match);
  });
}

/** Numbers to send; blank fields are left out so the API uses their defaults. */
export function toParams(values: Values): Record<string, number> {
  return Object.fromEntries(
    Object.entries(values)
      .filter(([, v]) => v.trim() !== "")
      .map(([k, v]) => [k, Number(v)]),
  );
}
