/*

MIT License

Copyright (c) 2018 Thomas Durieux

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

https://github.com/tdurieux/synctex-js

https://durieux.me/synctex-js/

*/

/*
 * Ported from LaTeX Workshop's src/locate/synctex/synctexjs.ts (which carries the
 * header above). Changes: the single parse loop is split into one handler per record
 * kind (same patterns, same semantics), no console logging, browser-only.
 */

export type Block = {
    type: string;
    parent: Block | Page;
    fileNumber: number;
    file: InputFile;
    line: number;
    left: number;
    bottom: number;
    width: number | undefined;
    height: number;
    depth?: number;
    blocks?: Block[];
    elements?: Block[];
    page: number;
};

export type InputFile = { path: string };
type InputFiles = { [fileNumber: string]: InputFile };

export type Page = { page: number; blocks: Block[]; type: string };
type Pages = { [pageNum: string]: Page };

export type LinePageBlocks = { [inputLineNum: number]: { [pageNum: number]: Block[] } };
type BlockNumberLine = { [inputFileFullPath: string]: LinePageBlocks };

export type PdfSyncObject = {
    offset: { x: number; y: number };
    version: string;
    files: InputFiles;
    pages: Pages;
    blockNumberLine: BlockNumberLine;
    hBlocks: Block[];
    numberPages: number;
};

function isBlock(b: Block | Page | undefined): b is Block {
    return !!b && (b as Block).parent !== undefined;
}

/** Scaled points per big point (synctex unit → PDF point). */
const UNIT = 65781.76;

const P = {
    input: /Input:([0-9]+):(.+)/,
    offset: /(X|Y) Offset:([0-9]+)/,
    openPage: /\{([0-9]+)$/,
    closePage: /\}([0-9]+)$/,
    vBlock: /\[([0-9]+),([0-9]+):(-?[0-9]+),(-?[0-9]+):(-?[0-9]+),(-?[0-9]+),(-?[0-9]+)/,
    closeV: /\]$/,
    hBlock: /\(([0-9]+),([0-9]+):(-?[0-9]+),(-?[0-9]+):(-?[0-9]+),(-?[0-9]+),(-?[0-9]+)/,
    closeH: /\)$/,
    element: /(.)([0-9]+),([0-9]+):(-?[0-9]+),(-?[0-9]+)(:?(-?[0-9]+))?/,
};

class SyncTexParser {
    readonly out: PdfSyncObject = {
        offset: { x: 0, y: 0 },
        version: "",
        files: Object.create(null) as InputFiles,
        pages: Object.create(null) as Pages,
        blockNumberLine: Object.create(null) as BlockNumberLine,
        hBlocks: [],
        numberPages: 0,
    };
    private currentPage: Page | undefined;
    private current: Block | Page | undefined;

    /** One line; the handlers are tried in the order of the original parser. */
    line(line: string): void {
        const handlers: [RegExp, (m: RegExpMatchArray) => boolean | void][] = [
            [P.input, (m) => void (this.out.files[m[1]] = { path: m[2] })],
            [P.offset, (m) => void (this.out.offset[m[1].toLowerCase() as "x" | "y"] = parseInt(m[2]) / UNIT)],
            [P.openPage, (m) => this.openPage(m)],
            [P.closePage, (m) => this.closePage(m)],
            [P.vBlock, (m) => this.openBlock(m, "vertical")],
            [P.closeV, () => this.closeBlock()],
            [P.hBlock, (m) => this.openBlock(m, "horizontal")],
            [P.closeH, () => this.closeBlock()],
            [P.element, (m) => this.element(m)],
        ];
        for (const [re, handle] of handlers) {
            const m = line.match(re);
            if (m && handle(m) !== false) return;
        }
    }

    private openPage(m: RegExpMatchArray): void {
        this.currentPage = { page: parseInt(m[1]), blocks: [], type: "page" };
        this.out.numberPages = Math.max(this.out.numberPages, this.currentPage.page);
        this.current = this.currentPage;
    }

    /** `false` = not handled (no open page): the line falls through to later patterns. */
    private closePage(m: RegExpMatchArray): boolean {
        if (this.currentPage === undefined) return false;
        this.out.pages[m[1]] = this.currentPage;
        this.currentPage = undefined;
        return true;
    }

    private openBlock(m: RegExpMatchArray, type: "vertical" | "horizontal"): void {
        if (this.currentPage === undefined || this.current === undefined) return;
        const block: Block = {
            type,
            parent: this.current,
            fileNumber: parseInt(m[1]),
            file: this.out.files[m[1]],
            line: parseInt(m[2]),
            left: Number(m[3]) / UNIT,
            bottom: Number(m[4]) / UNIT,
            width: Number(m[5]) / UNIT,
            height: Number(m[6]) / UNIT,
            blocks: [],
            elements: [],
            page: this.currentPage.page,
        };
        if (type === "vertical") block.depth = parseInt(m[7]);
        else this.out.hBlocks.push(block);
        this.current = block;
    }

    private closeBlock(): void {
        const cur = this.current;
        if (isBlock(cur) && isBlock(cur.parent) && cur.parent.blocks !== undefined) {
            cur.parent.blocks.push(cur);
            this.current = cur.parent;
        }
    }

    private element(m: RegExpMatchArray): void {
        const parent = this.current;
        if (this.currentPage === undefined || !isBlock(parent)) return;
        const fileNumber = parseInt(m[2]);
        const elem: Block = {
            type: m[1],
            parent,
            fileNumber,
            file: this.out.files[fileNumber],
            line: parseInt(m[3]),
            left: Number(m[4]) / UNIT,
            bottom: Number(m[5]) / UNIT,
            height: parent.height,
            width: m[7] ? Number(m[7]) / UNIT : undefined,
            page: this.currentPage.page,
        };
        if (elem.file === undefined) return;
        this.index(elem);
        parent.elements?.push(elem);
    }

    private index(elem: Block): void {
        const byFile = (this.out.blockNumberLine[elem.file.path] ??= Object.create(null) as LinePageBlocks);
        const byLine = (byFile[elem.line] ??= Object.create(null) as { [pageNum: number]: Block[] });
        (byLine[elem.page] ??= []).push(elem);
    }
}

export function parseSyncTex(pdfsyncBody: string): PdfSyncObject {
    const parser = new SyncTexParser();
    if (pdfsyncBody === undefined) return parser.out;
    const lines = pdfsyncBody.split("\n");
    parser.out.version = lines[0].replace("SyncTeX Version:", "");
    for (let i = 1; i < lines.length; i++) parser.line(lines[i]);
    return parser.out;
}
