// Plays the same as tests/term_player.npk in the terminal of xterm.js, and says it in the same form: `node xterm_player.cjs xterm-headless.js CASES`.
"use strict";
const fs = require("fs");
const { Terminal } = require(process.argv[2]);
console.warn = () => {};
const cases = fs.readFileSync(process.argv[3]);
const out = [];
const four = (v) => { const b = Buffer.alloc(4); b.writeUInt32LE(v >>> 0); return b; };
const two = (v) => { const b = Buffer.alloc(2); b.writeUInt16LE(v); return b; };
const text = (b) => Buffer.concat([four(b.length), b]);
const PALETTE = 0x80000000, USUAL = 0x80000100;
// Its colours: two bits that say which kind, and 24 for the number
const color = (v) => { const kind = (v >>> 24) & 3; return kind === 0 ? USUAL : kind === 3 ? v & 0xffffff : PALETTE + (v & 0xff); };

function cell(core, line, x) {
    const content = line._data[3 * x], ink = line._data[3 * x + 1], paper = line._data[3 * x + 2];
    const width = (content >>> 22) & 3;
    let word = content & 0x200000 ? line._combined[x] : content & 0x1fffff ? String.fromCodePoint(content & 0x1fffff) : " ";
    const ext = paper & 0x10000000 ? line._extendedAttrs[x] : undefined;
    let look = 0;
    const bit = (from, k, to) => { if ((from >>> k) & 1) look |= to; };
    bit(ink, 27, 1); bit(paper, 27, 2); bit(paper, 26, 4); bit(ink, 29, 8); bit(ink, 26, 16); bit(ink, 30, 32); bit(ink, 31, 64); bit(paper, 30, 128);
    let line_color = USUAL, address = "";
    if ((ink >>> 28) & 1) look |= (ext ? (ext._ext >>> 26) & 7 : 1) << 8;
    if (ext) {
        line_color = color(ext._ext & 0x3ffffff);
        if (ext._urlId) address = core._oscLinkService.getLinkData(ext._urlId)?.uri ?? "";
    }
    if (width === 2) look |= 2048;
    if (width === 0) { look |= 4096; word = " "; }
    const w = Buffer.from(word), a = Buffer.from(address);
    return Buffer.concat([Buffer.from([w.length]), w, four(color(ink & 0x3ffffff)), four(color(paper & 0x3ffffff)), two(look), four(line_color), Buffer.from([a.length]), a]);
}

for (let at = 0; at < cases.length;) {
    const size = Number(cases.readBigInt64LE(at)), n = [0, 1, 2, 3, 4, 5].map((k) => Number(cases.readBigInt64LE(at + 8 + 8 * k)));
    const stop = at + 56 + size;
    const t = new Terminal({ cols: n[0], rows: n[1], scrollback: n[2] + n[3], allowProposedApi: true, logLevel: "off" });
    const core = t._core, answers = [], seen = [];
    let title = "", bells = 0;
    t.onData((s) => answers.push(Buffer.from(s, "latin1")));
    t.onTitleChange((s) => { title = s; });
    t.onBell(() => { bells++; });
    let gone = 0, broken = false;
    for (let i = at + 56; i + 5 <= stop;) {
        const what = String.fromCharCode(cases[i]), long = cases.readUInt32LE(i + 1), data = cases.subarray(i + 5, i + 5 + long);
        i += 5 + long;
        // It has mistakes of its own, which end it. Such a case has no answer
        if (what === "f") { try { core.writeSync(new Uint8Array(data)); } catch (e) { broken = true; process.stderr.write(`${e.message}\n`); break; } gone = 0; }
        if (what === "s") t.resize(data.readUInt32LE(0), data.readUInt32LE(4));
        if (what === "v") { const b = core._bufferService.buffer; gone = Math.max(-b.ybase, Math.min(0, gone + data.readUInt32LE(0) - 1000000)); }
        if (what === "p") {
            const b = core._bufferService.buffer, first = b.ybase + gone;
            const m = core.coreService.decPrivateModes;
            const modes = (core.coreService.modes.insertMode ? 1 : 0) | (m.applicationCursorKeys ? 4 : 0) | (m.origin ? 8 : 0) | (m.wraparound ? 16 : 0) | (m.applicationKeypad ? 128 : 0) | (m.sendFocus ? 512 : 0) | (m.bracketedPasteMode ? 8192 : 0) | (core.coreService.isCursorHidden ? 0 : 64);
            seen.push(four(t.cols), four(t.rows), four(Math.min(b.x, t.cols - 1)), four(b.y), four(b.x >= t.cols ? 1 : 0), four(modes | (gone ? 0x40000000 : 0)), four(b.lines.length), four(first));
            seen.push(text(Buffer.from(title)), text(Buffer.alloc(0)), text(Buffer.concat(answers)), four(bells));
            for (let k = 0; k < bells; k++) seen.push(four(1), four(0), four(0), text(Buffer.alloc(0)));
            for (let y = 0; y < t.rows; y++) {
                const line = b.lines.get(first + y), next = b.lines.get(first + y + 1);
                seen.push(four(next && next.isWrapped ? 1 : 0), four(0));
                for (let x = 0; x < t.cols; x++) seen.push(cell(core, line, x));
            }
        }
    }
    const all = broken ? Buffer.alloc(0) : Buffer.concat(seen), head = Buffer.alloc(40);
    head.writeBigInt64LE(BigInt(all.length));
    out.push(head, all);
    t.dispose();
    at = stop;
}
fs.writeSync(1, Buffer.concat(out));
