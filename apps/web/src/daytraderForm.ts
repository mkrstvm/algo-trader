// A day-trader action's form, built from its inputs JSON Schema (pydantic's model_json_schema()).

export type FieldKind = "text" | "symbol" | "symbols" | "number" | "integer" | "boolean" | "choice";

export type FormField = {
  name: string;
  title: string;
  kind: FieldKind;
  required: boolean;
  choices?: string[];
  min?: number;
  max?: number;
  help?: string;
};

export type FormValues = Record<string, string>;

type Prop = {
  title?: unknown;
  type?: unknown;
  enum?: unknown;
  minimum?: unknown;
  maximum?: unknown;
  description?: unknown;
  anyOf?: Prop[];
};

const asNumber = (v: unknown) => (typeof v === "number" ? v : undefined);

/** An optional field is `anyOf: [<the type>, {type: "null"}]`: use the non-null branch. */
function core(p: Prop): Prop {
  const branch = p.anyOf?.find((b) => b.type !== "null");
  return branch ? { ...branch, title: p.title, description: p.description } : p;
}

function kindOf(name: string, p: Prop): FieldKind {
  if (Array.isArray(p.enum)) return "choice";
  if (p.type === "array") return "symbols";
  if (p.type === "boolean") return "boolean";
  if (p.type === "integer") return "integer";
  if (p.type === "number") return "number";
  return name === "symbol" ? "symbol" : "text";
}

export function formFields(schema: Record<string, unknown>): FormField[] {
  const props = (schema.properties ?? {}) as Record<string, Prop>;
  const required = new Set(Array.isArray(schema.required) ? (schema.required as string[]) : []);
  return Object.entries(props).map(([name, raw]) => {
    const p = core(raw);
    const kind = kindOf(name, p);
    return {
      name,
      title: typeof p.title === "string" ? p.title : name,
      kind,
      required: required.has(name),
      ...(kind === "choice" ? { choices: (p.enum as unknown[]).map(String) } : {}),
      ...(asNumber(p.minimum) !== undefined ? { min: asNumber(p.minimum) } : {}),
      ...(asNumber(p.maximum) !== undefined ? { max: asNumber(p.maximum) } : {}),
      ...(typeof p.description === "string" ? { help: p.description } : {}),
    };
  });
}

/** The form's starting values: each field's default as text ("" when there is none). */
export function initialValues(fields: FormField[], defaults: Record<string, unknown>): FormValues {
  return Object.fromEntries(
    fields
      .filter(
        (f) =>
          defaults[f.name] != null && !(Array.isArray(defaults[f.name]) && f.kind === "symbols"),
      )
      .map((f) => [f.name, String(defaults[f.name])]),
  );
}

/** What to send: blanks are left out (the API uses its default); text is sent exactly as typed. */
export function toInputs(fields: FormField[], values: FormValues): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const f of fields) {
    const raw = values[f.name];
    if (raw === undefined) continue;
    if (f.kind === "boolean") {
      out[f.name] = raw === "true";
      continue;
    }
    if (raw.trim() === "") continue;
    if (f.kind === "symbols") {
      out[f.name] = raw
        .split(/[\s,]+/)
        .filter(Boolean)
        .map((s) => s.toUpperCase());
    } else if (f.kind === "number" || f.kind === "integer") {
      out[f.name] = Number(raw);
    } else if (f.kind === "symbol") {
      out[f.name] = raw.trim().toUpperCase();
    } else {
      out[f.name] = raw;
    }
  }
  return out;
}
