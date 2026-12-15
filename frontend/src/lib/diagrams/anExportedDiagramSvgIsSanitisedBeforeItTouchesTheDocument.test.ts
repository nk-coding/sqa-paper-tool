import { describe, expect, it } from "vitest";
import { prepareSvg } from "./svgToPdf";

/** A diagram's SVG as a hostile editor could shape it: every way to run script or fetch a URL. */
const HOSTILE = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="100" height="50" onload="alert(1)">
<script>alert(2)</script>
<rect x="1" y="1" width="98" height="48" fill="#fff" onclick="alert(3)"/>
<image width="10" height="10" xlink:href="https://evil.example/track.png" onerror="alert(4)"/>
<image width="10" height="10" href="data:image/png;base64,iVBORw0KGgo="/>
<a xlink:href="javascript:alert(5)"><text x="5" y="20">click</text></a>
<a xlink:href="https://example.org/ok"><text x="5" y="40">link</text></a>
<foreignObject width="10" height="10"><iframe xmlns="http://www.w3.org/1999/xhtml" src="https://evil.example"/></foreignObject>
<animate attributeName="href" to="javascript:alert(6)"/>
<use href="https://evil.example/sprite.svg#x"/>
</svg>`;

/** M11a (ADR 3 §12): the exported SVG goes through DOMPurify before svgToPdf attaches it. */
describe("an exported diagram SVG is sanitised before it touches the document", () => {
    it("drops scripts, event handlers, foreign HTML and javascript: links", () => {
        const svg = prepareSvg(HOSTILE);
        const markup = new XMLSerializer().serializeToString(svg);
        expect(svg.querySelector("script, foreignObject, iframe, animate")).toBeNull();
        expect(markup).not.toMatch(/\son\w+=/i);
        expect(markup).not.toContain("javascript:");
        expect(markup).not.toContain("alert");
    });

    it("keeps the drawing, data: images and ordinary links, and fetches nothing from elsewhere", () => {
        const svg = prepareSvg(HOSTILE);
        const markup = new XMLSerializer().serializeToString(svg);
        expect(svg.querySelector("rect")).not.toBeNull();
        expect(svg.textContent).toContain("click");
        expect(markup).toContain("data:image/png;base64");
        expect(markup).toContain("https://example.org/ok");
        expect(markup).not.toContain("evil.example");
    });
});
