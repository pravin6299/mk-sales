import { describe, expect, it } from "vitest";

import { selectWorkspace } from "./api";

const pilot = {
  id: "pilot", name: "MK Publicity Demo", role: "owner",
  currency: "INR", timezone: "Asia/Kolkata", modules: ["crm"],
};
const studio = { ...pilot, id: "studio", name: "Sample Creative Studio", role: "sales" };

describe("workspace selection", () => {
  it("selects only from current memberships", () => {
    expect(selectWorkspace([pilot, studio], "studio")).toBe(studio);
    expect(selectWorkspace([pilot], "studio")).toBe(pilot);
    expect(selectWorkspace([], "studio")).toBeUndefined();
  });
});
