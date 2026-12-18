// Guard (docs/develop/architecture.md, "Installed app"): the installed app asks for the window
// controls in its own top row (manifest display_override), is called "SQA Paper", and takes the
// desk's colour for its title bar. Its bars keep clear of the OS's buttons: macOS's at the left
// (the rail's logo moves right of them), Windows' and Linux's at the right.
import { describe, expect, it } from "vitest";
import manifestText from "../../../public/site.webmanifest?raw";
import { DESK_COLOR } from "@/stores/settings";
import { LOGO_RESERVE, logoShift, titlebarInsets } from "./windowControls";

const VW = 1400;
const mac = { x: 78, width: VW - 78, height: 32 };
const windows = { x: 0, width: VW - 138, height: 33 };

describe("the installed app", () => {
    it("asks for the window controls overlay, falls back to a standalone window, and is called SQA Paper", () => {
        const manifest = JSON.parse(manifestText);
        expect(manifest.display_override).toEqual(["window-controls-overlay", "standalone"]);
        expect(manifest.name).toBe("SQA Paper");
        expect(manifest.short_name).toBe("SQA Paper");
        expect(manifest.theme_color).toBe(DESK_COLOR.light);
    });

    it("keeps a bar beside the rail clear of macOS's buttons and the moved logo", () => {
        expect(logoShift(mac)).toBe(74);
        expect(titlebarInsets({ left: 48, right: 600, top: 0 }, mac, VW)).toEqual({ left: 78 + LOGO_RESERVE - 48, right: 0 });
    });

    it("keeps the rightmost bar clear of Windows' buttons, and leaves the logo where it is", () => {
        expect(logoShift(windows)).toBe(0);
        expect(titlebarInsets({ left: 900, right: VW - 4, top: 0 }, windows, VW)).toEqual({ left: 0, right: 134 });
        expect(titlebarInsets({ left: 48, right: 900, top: 0 }, windows, VW)).toEqual({ left: 0, right: 0 });
    });

    it("changes nothing without the overlay, or for a bar below the title bar", () => {
        expect(titlebarInsets({ left: 48, right: VW, top: 0 }, null, VW)).toEqual({ left: 0, right: 0 });
        expect(titlebarInsets({ left: 48, right: VW, top: 40 }, windows, VW)).toEqual({ left: 0, right: 0 });
        expect(logoShift(null)).toBe(0);
    });
});
