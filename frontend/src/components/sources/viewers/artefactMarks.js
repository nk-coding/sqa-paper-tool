/*
 * Runs inside the sandboxed frame of an HTML artefact, as the first script of the page
 * (lib/sources/artefact.ts `artefactPage` puts it right behind the no-network policy). It draws the
 * marks over the page (the chosen element, the elements claims cite, the one under the pointer) and
 * says which citable element was clicked. Rules: docs/develop/claim-verification.md "The sandboxed viewer".
 *
 * It is plain text to the app (`?raw`), never imported as a module. The page's own scripts run after it
 * and are not trusted: the only way out is a MessagePort kept in this closure, handed to the app before
 * any of them runs, and only real (`isTrusted`) clicks count. It changes nothing of the page but one
 * overlay element with a closed shadow root.
 */
(() => {
    "use strict";
    /** What the server's static text leaves out (`DROPPED` in sources/resolve/html.py). */
    const DROPPED = "script,style,template,noscript,head,iframe,object,embed";
    /** Clicks on these belong to the page. */
    const CONTROLS = "a[href],button,input,select,textarea,label,option,audio,video,[contenteditable],[onclick],[role=button],[role=tab],[role=link],[role=checkbox],[role=switch],[role=menuitem]";
    /** A page that changes all the time is read again at most this often (ms). */
    const REREAD = 250;
    /** The chosen element must be missing this long (ms) before the app hears so: pages load and redraw in steps. */
    const MISSING = 1000;
    /** Text compared per element: more would only cost time, equal texts are told apart by their order. */
    const COMPARED = 240;
    const STYLE = `
        i { position: absolute; box-sizing: border-box; border-radius: 4px; pointer-events: none; }
        .cited { background: rgb(40 120 200 / .10); box-shadow: inset 0 -2px 0 rgb(40 120 200 / .55); }
        .hover { border: 1.5px dashed rgb(40 120 200 / .75); }
        .chosen { border: 2px solid rgb(40 120 200); background: rgb(40 120 200 / .14); box-shadow: 0 0 0 1px rgb(255 255 255 / .7); }`;

    const channel = new MessageChannel();
    const send = channel.port1.postMessage.bind(channel.port1);
    let state = { elements: [], chosen: null, cited: [], pick: false };
    let byKey = new Map();
    let byElement = new Map();
    let stale = true;
    let readAt = -REREAD;
    let hovered = null;
    /** The chosen element still has to be brought into view (until the reader scrolls). */
    let reveal = false;
    /** The element clicked last: it is under the pointer, so choosing it scrolls nothing. */
    let picked = null;
    let reported = null;
    let missing = 0;
    let queued = false;

    const squash = (text) => text.replace(/[\s|]+/g, "");

    /** The static text of a live element, as the server reads it: without scripts, spaces and cell bars. */
    function textOf(element) {
        const walker = document.createTreeWalker(element, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
            acceptNode: (node) => (node.nodeType === 1 && node.matches(DROPPED) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
        });
        let out = "";
        while (out.length < COMPARED && walker.nextNode()) {
            if (walker.currentNode.nodeType === 3) out += squash(walker.currentNode.data);
        }
        return out.slice(0, COMPARED);
    }

    /**
     * Find the citable elements on the live page: by id, else (generated keys such as `p.3`) by tag and
     * text, equal ones in document order. Counting tags would go wrong as soon as a script adds one.
     */
    function index() {
        stale = false;
        readAt = performance.now();
        byKey = new Map();
        byElement = new Map();
        const taken = new Map();
        const add = (key, element) => {
            byKey.set(key, element);
            byElement.set(element, key);
        };
        const waiting = new Map();
        const tags = new Set();
        for (const e of state.elements) {
            if (e.generated) {
                const sign = `${e.tag}:${squash(e.text || "").slice(0, COMPARED)}`;
                if (!waiting.has(sign)) waiting.set(sign, []);
                waiting.get(sign).push(e.key);
                tags.add(e.tag);
            } else {
                const element = document.getElementById(e.key);
                if (element) add(e.key, element);
            }
        }
        if (!tags.size || !document.body) return;
        for (const element of document.body.querySelectorAll([...tags].join(","))) {
            if (byElement.has(element) || element.closest(DROPPED)) continue;
            const sign = `${element.localName}:${textOf(element)}`;
            const nth = taken.get(sign) || 0;
            const key = (waiting.get(sign) || [])[nth];
            if (!key) continue;
            taken.set(sign, nth + 1);
            add(key, element);
        }
    }

    /** The innermost citable element around a node. */
    function citable(node) {
        let element = node && (node.nodeType === 1 ? node : node.parentElement);
        while (element && !byElement.has(element)) element = element.parentElement;
        return element || null;
    }

    /** Whether a click there belongs to the page (a link, a button, a sortable header, …). */
    function belongsToPage(target) {
        return !(target instanceof Element) || !!target.closest(CONTROLS) || getComputedStyle(target).cursor === "pointer";
    }

    // ── drawing ──────────────────────────────────────────────────────────────────────────

    const host = document.createElement("div");
    host.setAttribute("aria-hidden", "true");
    host.style.cssText = "all:initial!important;position:fixed!important;inset:0!important;overflow:hidden!important;pointer-events:none!important;z-index:2147483647!important";
    const layer = host.attachShadow({ mode: "closed" });
    const style = document.createElement("style");
    style.textContent = STYLE;

    /** The visible part of an element's box: what a scrolling container around it hides is cut off. */
    function boxOf(element) {
        const r = element.getBoundingClientRect();
        const box = { left: r.left - 3, top: r.top - 2, right: r.right + 3, bottom: r.bottom + 2 };
        if (!r.width || !r.height) return null;
        for (let up = element.parentElement; up && up !== document.body && up !== document.documentElement; up = up.parentElement) {
            if (getComputedStyle(up).overflow === "visible") continue;
            const c = up.getBoundingClientRect();
            box.left = Math.max(box.left, c.left);
            box.top = Math.max(box.top, c.top);
            box.right = Math.min(box.right, c.right);
            box.bottom = Math.min(box.bottom, c.bottom);
        }
        return box.right > box.left && box.bottom > box.top ? box : null;
    }

    function bringIntoView(element) {
        for (let up = element.parentElement; up; up = up.parentElement) {
            if (up.localName === "details") up.open = true;
        }
        const r = element.getBoundingClientRect();
        const tall = r.height > innerHeight;
        const box = boxOf(element);
        const inside = tall ? r.top < innerHeight / 2 && r.bottom > innerHeight / 2 : r.top >= 0 && r.bottom <= innerHeight;
        const whole = !!box && box.bottom - box.top >= r.height;
        if (!inside || !(whole || tall)) element.scrollIntoView({ block: tall ? "start" : "center", inline: "nearest" });
    }

    function draw() {
        queued = false;
        if (!document.body) return;
        if (stale) {
            const wait = readAt + REREAD - performance.now();
            if (wait > 0) setTimeout(redraw, wait);
            else index();
        }
        if (!host.isConnected) document.documentElement.append(host);
        const chosen = byKey.get(state.chosen);
        if (chosen && reveal) bringIntoView(chosen);
        const origin = host.getBoundingClientRect();
        const marks = [], names = [];
        const mark = (element, kind) => {
            const box = element && boxOf(element);
            if (!box) return;
            const i = document.createElement("i");
            i.className = kind;
            i.style.cssText = `left:${box.left - origin.left}px;top:${box.top - origin.top}px;width:${box.right - box.left}px;height:${box.bottom - box.top}px`;
            marks.push(i);
            names.push(`${kind}:${byElement.get(element)}`);
        };
        for (const key of state.cited) if (key !== state.chosen) mark(byKey.get(key), "cited");
        if (hovered && hovered !== chosen) mark(hovered, "hover");
        mark(chosen, "chosen");
        layer.replaceChildren(style, ...marks);
        if (host.dataset.sqaMarks !== names.join(" ")) host.dataset.sqaMarks = names.join(" "); // what is drawn, for tests
        report();
    }

    const isShown = () => !!byKey.get(state.chosen) && byKey.get(state.chosen).getClientRects().length > 0;

    function say(shown) {
        clearTimeout(missing);
        missing = 0;
        if (!state.chosen || reported === `${state.chosen}:${shown}`) return;
        reported = `${state.chosen}:${shown}`;
        send({ chosen: state.chosen, shown });
    }

    /** Tell the app whether the chosen element can be seen: at once when it can, else only when that lasts. */
    function report() {
        if (!state.chosen || document.readyState !== "complete") return;
        if (isShown()) say(true);
        else missing ||= setTimeout(() => {
            if (stale) index();
            say(isShown());
        }, MISSING);
    }

    function redraw() {
        if (queued) return;
        queued = true;
        requestAnimationFrame(draw);
    }

    // ── events ───────────────────────────────────────────────────────────────────────────

    channel.port1.onmessage = ({ data }) => {
        if (data.chosen !== state.chosen) reveal = !!data.chosen && data.chosen !== picked;
        picked = null;
        clearTimeout(missing);
        missing = 0;
        if (data.elements) stale = true;
        state = { ...state, ...data };
        if (!state.pick) hovered = null;
        redraw();
    };

    addEventListener("click", (event) => {
        if (!event.isTrusted || !state.pick) return;
        const selection = getSelection();
        const dragged = selection && !selection.isCollapsed && selection.rangeCount ? selection.getRangeAt(0).commonAncestorContainer : null;
        if (!dragged && belongsToPage(event.target)) return;
        if (stale) index();
        const element = citable(dragged || event.target);
        if (!element) return;
        picked = byElement.get(element);
        send({ pick: picked });
    }, true);
    addEventListener("pointermove", (event) => {
        if (!state.pick || event.pointerType === "touch") return;
        const next = belongsToPage(event.target) ? null : citable(event.target);
        if (next === hovered) return;
        hovered = next;
        redraw();
    }, { capture: true, passive: true });
    document.documentElement.addEventListener("pointerleave", () => {
        hovered = null;
        redraw();
    });

    // The reader took over: a late layout shift no longer scrolls back to the chosen element.
    for (const type of ["wheel", "touchmove", "keydown", "pointerdown"]) addEventListener(type, () => (reveal = false), { capture: true, passive: true });
    for (const type of ["scroll", "resize", "toggle", "transitionend", "animationend"]) addEventListener(type, redraw, { capture: true, passive: true });
    // The page is complete: read it now, whatever was read of it while it was loading.
    for (const type of ["DOMContentLoaded", "load"]) addEventListener(type, () => {
        readAt = -REREAD;
        stale = true;
        redraw();
    });
    new MutationObserver((records) => {
        if (records.every((r) => r.target === host)) return;
        if (records.some((r) => r.type !== "attributes" || r.attributeName === "id")) stale = true;
        redraw();
    }).observe(document, { childList: true, subtree: true, characterData: true, attributes: true });

    parent.postMessage("sqa-artefact-marks", "*", [channel.port2]);
})();
