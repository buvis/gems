// Run through gen_waypoint_plan_fixtures.py. The comparison path never loads the test harness.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { isDeepStrictEqual } from "node:util";

const [, , mode, home] = process.argv;
const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 22 || (major === 22 && minor < 15)) throw Error("Node 22.15 or later required");
const source = "mods/tab-notes/plan.js";
const suite = "mods/tab-notes/plan.test.mjs";
// Their rule names only: these suites need the Herdr host harness, so they are read, never run.
const named = ["bin/plan.test.mjs", "mods/tab-notes/edit.test.mjs", "mods/tab-notes/save.test.mjs", "mods/tab-notes/run.test.mjs"];
const spec = "docs/worktree-plan.md";
const url = (file) => pathToFileURL(resolve(home, file)).href;
const moduleSource = (code) => ({ url: "data:text/javascript," + encodeURIComponent(code), shortCircuit: true });

const host = registerHooks({
  resolve(name, context, next) {
    return name === "herdr"
      ? moduleSource("export const exec = (...args) => globalThis.__herdr.exec(...args)")
      : next(name, context);
  },
});
const plan = await import(url(source));
host.deregister();

function readPlan(p, text) {
  return { parse: p.parse(text), lint: p.lint(text), current: p.current(text), outline: p.outline(text), waits: p.waits(text) };
}

function exerciseEdits(p, text, i) {
  p.content(text, i);
  p.details(text, i);
  p.toggle(text, i, "2026-12-25");
  p.point(text, i);
  p.add(text, "Insert", i);
  p.retitle(text, i, "Rename");
  p.redetail(text, i, "New detail");
  p.setWait(text, i, "review", "true");
  p.endWait(text, i);
  p.follow(text, i, p.remove(text, i));
  for (const by of [-1, 1]) {
    p.moved(text, i, by);
    p.shift(text, i, by);
  }
}

function exerciseExamples(p, doc) {
  for (const [, block] of doc.matchAll(/^```\w+\n([\s\S]*?)\n```$/gm)) readPlan(p, block);
  const tabs = Array.from({ length: 6 }, (_, i) => " ".repeat(i) + "\t- Task");
  const endings = [..."\x1c\x1d\x1e\x1f\r"].map((end) => "1. Task" + end);
  const composite = "# Plan\n\n1. Build\n   detail\n2. Test\n```\n- Sample\n```\n";
  for (const text of ["١. Task", "\u00a0- Task", "\ufeff- Task", ...tabs, ...endings, composite]) {
    readPlan(p, text);
    p.repair(text);
    p.tidy(text);
    exerciseEdits(p, text, 0);
  }
  for (let i = -1; i <= composite.split("\n").length; i++) exerciseEdits(p, composite, i);
  for (const size of [300, 301]) {
    p.unfit("x".repeat(size));
    p.visible("x".repeat(size));
  }
  for (const size of [158, 159]) p.verdict({ code: 1, stderr: "x".repeat(size) + "😀" });
  for (const mark of ["😀", "𝄞", "!", "※"]) p.lint(`- [${mark}] text`);
  for (const label of ["9007199254740993", "1000000000000000128", "1" + "0".repeat(21), "9".repeat(4301)]) {
    p.tidy(label + ". x");
    p.tidy(label + ". x\n1. y");
    p.add(label + ". x", "y");
  }
  for (const details of [
    "", " parallel: hidden src", "~~~\nparallel: hidden src\n~~~",
    "run: session\ncheck: `npm test`\nagent: codex high\nparallel: panels src/list tests/list\nparallel: docs README.md",
    "~~~~\n~~~\nrun: hidden\n~~~~\nparallel: `docs\ufeffREADME.md`\nrun: hidden\r",
  ]) {
    p.runnerLines(details);
    p.parallel(details);
  }
  for (const file of ["src/ui", "src/ui/list", "src/uix", "src/UI/list"]) p.covers("src/ui", file);
  const first = "1. List\n   run: session\n   check: true\n   parallel: panels src/list";
  const second = first.replace("1. List", "2. Tree").replace("src/list", "src/tree");
  for (const path of ["SRC/list", "Src", "src/list/item", "src/listing", ".GiT/config", "docs/dev", "src/../lib"]) {
    p.lint(first + "\n" + second.replace("src/tree", path));
  }
  p.lint(first + "\n>>> " + second);
  p.lint(first + "\n- Review\n" + second.replace("src/tree", "src/list"));
  p.lint(first.replace("session", "prd 00231"));
  p.lint(first + "\n   parallel: panels tests");
  p.lint(first.replace("List", "List (waiting for review)") + "\n   Wait check: `true`");
}

async function record() {
  const { after, test } = await import("node:test");
  const sha256 = {};
  for (const file of [source, suite, spec]) {
    sha256[file] = createHash("sha256").update(readFileSync(resolve(home, file))).digest("hex");
  }
  const calls = [], names = new Set();
  const sync = Object.keys(plan).filter((key) =>
    typeof plan[key] === "function" && plan[key].constructor.name !== "AsyncFunction");
  const wrapped = Object.fromEntries(sync.map((fn) => [fn, (...args) => {
    const result = plan[fn](...args);
    if (!(result instanceof Promise)) calls.push({ fn, args, result });
    return result;
  }]));
  globalThis.recordedPlan = { ...plan, ...wrapped };
  globalThis.registerRule = (name, ...args) => {
    names.add(name);
    return test(name, ...args);
  };
  const hooks = registerHooks({
    resolve(name, context, next) {
      if (context.parentURL === url(suite)) {
        if (name === "./plan.js") return moduleSource("export const {" + Object.keys(plan).join(",") + "} = globalThis.recordedPlan");
        if (name === "node:test") return moduleSource("export const test = globalThis.registerRule");
      }
      return next(name, context);
    },
  });
  after(() => {
    exerciseExamples(wrapped, readFileSync(resolve(home, spec), "utf8"));
    // Keep conversion outside Herdr's timing assertions. A round trip rejects even nested
    // undefined values, Error instances and anything else JSON would silently change.
    const entries = new Set(), seen = new Set();
    for (const call of calls) {
      let line;
      try {
        line = JSON.stringify(call, (key, value) => {
          // A lone UTF-16 surrogate survives a JS round trip but breaks other JSON readers.
          if (!key.isWellFormed() || (typeof value === "string" && !value.isWellFormed())) return undefined;
          return value;
        });
      } catch (error) {
        if (error instanceof TypeError) continue; // BigInt or cyclic structure
        throw error;
      }
      if (isDeepStrictEqual(call, JSON.parse(line))) {
        entries.add(line);
        seen.add(call.fn);
      }
    }
    const exports = sync.filter((fn) => fn !== "probe").sort();
    for (const fn of exports) if (!seen.has(fn)) throw Error("Missing reference call for " + fn);
    const header = { node: process.version, sha256, exports };
    process.stdout.write(JSON.stringify([...names].sort()) + "\n");
    process.stdout.write('{"header":' + JSON.stringify(header) + ',"entries":[\n' + [...entries].sort().join(",\n") + "\n]}\n");
  });
  for (const file of named) {
    for (const [, literal] of readFileSync(resolve(home, file), "utf8").matchAll(/^test\(("(?:[^"\\\n]|\\.)*")/gm)) names.add(JSON.parse(literal));
  }
  await import(url(suite));
  hooks.deregister();
}

if (mode === "--compare") {
  process.stdout.write(JSON.stringify(readPlan(plan, readFileSync(0, "utf8"))) + "\n");
} else if (mode === "--record") {
  await record();
} else {
  throw Error("Expected --record or --compare followed by the Herdr home");
}
