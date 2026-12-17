import { describe, expect, it } from "vitest";

import { daytraderSkills } from "./daytraderFixtures";
import { formFields, initialValues, toInputs } from "./daytraderForm";

function schemaOf(skillId: string, actionId: string) {
  const skill = daytraderSkills.find((s) => s.id === skillId);
  const action = skill?.actions.find((a) => a.id === actionId);
  if (!action) throw new Error(`${skillId}/${actionId}`);
  return action;
}

describe("day-trader forms", () => {
  it("maps integers, choices and symbols", () => {
    const { inputs_schema } = schemaOf("entry", "check");
    const fields = formFields(inputs_schema);
    expect(fields.map((f) => [f.name, f.kind, f.required])).toEqual([
      ["symbol", "symbol", true],
      ["setup", "choice", false],
      ["level", "number", false],
    ]);
    expect(fields[1]?.choices).toEqual(["orb", "level"]);
    expect(fields[1]?.help).toBe("orb: opening-range breakout; level: your price");
  });

  it("maps a symbols list, a boolean, and an optional text and time", () => {
    expect(formFields(schemaOf("news", "check").inputs_schema)[0]?.kind).toBe("symbols");
    expect(formFields(schemaOf("budget", "size").inputs_schema)[0]?.kind).toBe("boolean");
    const at = formFields(schemaOf("scanner", "orb").inputs_schema)[0];
    expect([at?.kind, at?.required]).toEqual(["text", false]);
    const hours = formFields(schemaOf("news", "check").inputs_schema)[1];
    expect([hours?.kind, hours?.min, hours?.max]).toEqual(["integer", 1, 168]);
  });

  it("starts from the defaults", () => {
    const action = schemaOf("scanner", "daily");
    expect(initialValues(formFields(action.inputs_schema), action.defaults)).toEqual({
      show: "25",
    });
  });

  it("toInputs drops blanks, splits symbols and converts numbers", () => {
    const fields = formFields(schemaOf("news", "check").inputs_schema);
    expect(toInputs(fields, { symbols: "tcs, infy  RELIANCE", hours: "12" })).toEqual({
      symbols: ["TCS", "INFY", "RELIANCE"],
      hours: 12,
    });
    expect(toInputs(fields, { symbols: " ", hours: "" })).toEqual({});
    const size = formFields(schemaOf("budget", "size").inputs_schema);
    expect(toInputs(size, { limit: "true" })).toEqual({ limit: true });
    expect(toInputs(size, { limit: "false" })).toEqual({ limit: false });
  });

  it("keeps a reply exactly as typed", () => {
    const fields = formFields(schemaOf("broker", "approve").inputs_schema);
    expect(toInputs(fields, { index: "1", reply: "yes please " })).toEqual({
      index: 1,
      reply: "yes please ",
    });
  });
});
