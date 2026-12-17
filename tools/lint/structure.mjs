#!/usr/bin/env node
// Every file in the repo must sit where structure.config.json allows it. Identical in both repos.
//   node tools/lint/structure.mjs            check every tracked and new file
//   node tools/lint/structure.mjs <file...>  check those files only (editor / agent hook)
//
// structure.config.json:
//   allow:    [{ files, why }]  a file must match one `files` pattern.
//   ignore:   [pattern]         generated output with its own check.
//   roles:    [{ files, within, why }]  a file matching `files` must also match `within`: a name
//             that says what a file is (use-*, *-store) pins its folder, and a role folder
//             (hooks/, stores/) holds only that role.
//   requires: [{ if, then, why, baseline }]  a file matching `if` needs a file matching `then`
//             (e.g. a service needs its spec). `baseline` lists the files that predate the rule;
//             it may only shrink, and an entry that is no longer needed is an error.
//   groups:   [{ files, except, min, why, baseline }]  among the files matching `files`, `min` or more in
//             one folder whose names start with the same word (`run-view.ts`, `run-list.ts`; a
//             leading `use-` is skipped) belong in a sub-folder named after that word. A word that
//             names the folder or one above it (`tasks.service.ts` in `tasks/`, `report.module.ts` in
//             `report-imports/`) is fine.
//             Baseline entries are `<folder>/<word>-*`.
//   forbid:   [{ files, except, why, baseline }]  no file may match `files` unless it matches
//             one `except` pattern: vague names (utils, helpers, *-a), folders nested too deep.
//   pairs:    [{ files, sources, except, why, baseline }]  a spec matching `files` needs a source
//             beside it with the same name and one of the `sources` extensions, so a spec cannot
//             outlive the code it tests. `<source>.<scenario>.spec.ts` groups specs of one source.
//   tests:    [{ files, why }]  a spec matching `files` sits in a `__tests__/` folder beside its
//             source (`run/__tests__/run-view.spec.ts` tests `run/run-view.ts`); a spec no rule
//             covers stays beside its source. Inside `__tests__/` every other check sees a file as
//             if it sat one folder up.
// Patterns: `*` one segment part, `**` any depth, `{a,b}` either, `<name>` one segment that must
// be the same everywhere it appears and can be reused in `then`.
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { relative, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '../..');
const config = JSON.parse(readFileSync(resolve(root, 'structure.config.json'), 'utf8'));

const escape = (text) => text.replaceAll(/[.+?^$()|\\]/g, '\\$&');
/** The `{a,b}` group opening at `start`: its closing index and its top-level options (groups nest). */
function braceAt(pattern, start) {
  const options = [];
  let depth = 0;
  let from = start + 1;
  for (let i = start; i < pattern.length; i += 1) {
    if (pattern[i] === '{') depth += 1;
    else if (pattern[i] === '}') depth -= 1;
    if (depth === 0) return { end: i, options: [...options, pattern.slice(from, i)] };
    if (depth === 1 && pattern[i] === ',') {
      options.push(pattern.slice(from, i));
      from = i + 1;
    }
  }
  throw new Error(`structure.config.json: unclosed { in ${pattern}`);
}

function toSource(pattern, seen) {
  let source = '';
  for (let i = 0; i < pattern.length; i += 1) {
    const rest = pattern.slice(i);
    if (rest.startsWith('**/')) {
      source += '(?:.*/)?';
      i += 2;
    } else if (rest.startsWith('**')) {
      source += '.*';
      i += 1;
    } else if (rest[0] === '*') source += '[^/]*';
    else if (rest[0] === '[') {
      const end = pattern.indexOf(']', i);
      source += pattern.slice(i, end + 1);
      i = end;
    } else if (rest[0] === '{') {
      const { end, options } = braceAt(pattern, i);
      source += `(?:${options.map((option) => toSource(option, seen)).join('|')})`;
      i = end;
    } else if (rest[0] === '<') {
      const end = pattern.indexOf('>', i);
      const name = pattern.slice(i + 1, end);
      source += seen.has(name) ? `\\k<${name}>` : `(?<${name}>[^/]+)`;
      seen.add(name);
      i = end;
    } else source += escape(rest[0]);
  }
  return source;
}
const compile = (pattern) => new RegExp(`^${toSource(pattern, new Set())}$`);
const staticPrefix = (pattern) => pattern.slice(0, pattern.search(/[*{<[]|$/)).replace(/[^/]*$/, '');

const allow = config.allow.map((rule) => ({ ...rule, re: compile(rule.files) }));
const ignore = (config.ignore ?? []).map(compile);
const roles = (config.roles ?? []).map(({ files, within, why }) => ({
  within,
  why,
  re: compile(files),
  withinRe: compile(within),
}));

const compileAll = (patterns) => (patterns ?? []).map(compile);
const matchesAny = (res, file) => res.some((re) => re.test(file));

const listed = execFileSync('git', ['ls-files', '--cached', '--others', '--exclude-standard'], {
  cwd: root,
  encoding: 'utf8',
})
  .split('\n')
  .filter((file) => file && existsSync(resolve(root, file)));
const all = new Set(listed);

const args = process.argv.slice(2).map((file) => relative(root, resolve(process.cwd(), file)));
const targets = args.length > 0 ? args.filter((file) => !file.startsWith('..')) : listed;
/** Where a file counts as sitting: `__tests__/` belongs to the folder above it. */
const placed = (file) => file.replace('/__tests__/', '/');

function roleProblems(file) {
  if (ignore.some((re) => re.test(file))) return [];
  return roles
    .filter((rule) => rule.re.test(placed(file)) && !rule.withinRe.test(placed(file)))
    .map((rule) => `${file}: must match ${rule.within} (${rule.why}).`);
}

function placementProblem(file) {
  if (ignore.some((re) => re.test(file)) || allow.some((rule) => rule.re.test(placed(file)))) return null;
  // Show what the nearest folder does allow, so the fix is to move or rename the file.
  const candidates = allow.filter((rule) => file.startsWith(staticPrefix(rule.files)));
  const deepest = Math.max(0, ...candidates.map((rule) => staticPrefix(rule.files).length));
  const nearby = candidates
    .filter((rule) => staticPrefix(rule.files).length === deepest)
    .map((rule) => `\n      ${rule.files}  (${rule.why})`)
    .join('');
  const hint = nearby ? ' Allowed here:' + nearby : '';
  return `${file}: not an allowed place for this file.${hint}`;
}

function requireProblems(rule) {
  const re = compile(rule.if);
  const baseline = new Set(rule.baseline ?? []);
  const out = [];
  for (const file of targets) {
    const match = re.exec(file);
    if (!match) continue;
    const wanted = rule.then.replaceAll(/<([^>]+)>/g, (_, name) => match.groups?.[name] ?? '');
    const wantedRe = compile(wanted);
    const found = [...all].some((other) => wantedRe.test(other));
    if (found && baseline.has(file)) out.push(`${file}: now has ${wanted}; remove it from the baseline.`);
    if (!found && !baseline.has(file)) out.push(`${file}: needs ${wanted} (${rule.why}).`);
  }
  // Stale entries only show up when the whole repo is checked.
  const stale = args.length === 0 ? [...baseline].filter((file) => !all.has(file)) : [];
  return [...out, ...stale.map((file) => `${file}: gone; remove it from the baseline.`)];
}

// Turns found problems into messages, honouring the rule's baseline (which may only shrink).
function againstBaseline(rule, found) {
  const baseline = new Set(rule.baseline ?? []);
  const out = [...found].filter(([key]) => !baseline.has(key)).map(([, message]) => `${message} (${rule.why}).`);
  if (args.length > 0) return out;
  const fixed = [...baseline].filter((key) => !found.has(key));
  return [...out, ...fixed.map((key) => `${key}: fixed or gone; remove it from the baseline.`)];
}

const folderOf = (file) => file.slice(0, file.lastIndexOf('/'));
const nameOf = (file) => file.slice(file.lastIndexOf('/') + 1);
const isSpec = (file) => /\.(spec|test|e2e-spec)\.[cm]?[jt]sx?$/.test(file);

/** First word of a file name: `run-view.ts` → run, `use-run-save.ts` → run, `tasks.service.ts` → tasks. */
const wordOf = (file) => nameOf(file).replace(/^use-/, '').split(/[-.]/)[0];
const namesFolder = (word, folder) =>
  folder.split('/').some((part) => [word, `${word}s`, `${word}es`].includes(part) || part.startsWith(`${word}-`));

/** The rule's files in the checked folders, keyed `<folder>/<word>-*`. */
function filesByWord(rule) {
  const re = compile(rule.files);
  const skip = [...ignore, ...compileAll(rule.except)];
  const folders = new Set(targets.map(folderOf));
  const byWord = new Map();
  const counted = [...all].filter(
    (file) =>
      folders.has(folderOf(file)) &&
      !file.includes('/__tests__/') &&
      re.test(file) &&
      !isSpec(file) &&
      !matchesAny(skip, file),
  );
  const words = new Set(counted.map((file) => `${folderOf(file)}/${wordOf(file)}`));
  for (const file of counted) {
    // `todos.ts` joins `todo-sections.ts`: a plural counts as its singular when both appear.
    const plain = `${folderOf(file)}/${wordOf(file)}`;
    const single = plain.replace(/e?s$/, '');
    const word = single !== plain && words.has(single) ? single : plain;
    const key = `${word}-*`;
    byWord.set(key, [...(byWord.get(key) ?? []), nameOf(file)]);
  }
  return byWord;
}

function groupProblems(rule) {
  const found = new Map();
  for (const [key, names] of filesByWord(rule)) {
    const folder = folderOf(key);
    const word = nameOf(key).slice(0, -2);
    if (names.length < rule.min || namesFolder(word, folder)) continue;
    const list = names.toSorted().join(', ');
    found.set(key, `${key}: ${names.length} files (${list}) belong in ${folder}/${word}/`);
  }
  return againstBaseline(rule, found);
}

function forbidProblems(rule) {
  const re = compile(rule.files);
  const except = compileAll(rule.except);
  const hits = targets.filter((file) => re.test(placed(file)) && !matchesAny(except, placed(file)));
  return againstBaseline(rule, new Map(hits.map((file) => [file, `${file}: not allowed`])));
}

function pairProblems(rule) {
  const re = compile(rule.files);
  const except = compileAll(rule.except);
  const found = new Map();
  for (const file of targets) {
    if (!re.test(placed(file)) || matchesAny(except, placed(file))) continue;
    const base = placed(file).replace(/\.(spec|test)\.[cm]?[jt]sx?$/, '');
    // `cells.vehicle-change.spec.ts` is one scenario of `cells.ts`.
    const source = base.replace(/^(.*\/[^./]+)\..*$/, '$1');
    if (rule.sources.some((ext) => all.has(`${base}${ext}`) || all.has(`${source}${ext}`))) continue;
    found.set(file, `${file}: no ${nameOf(base)}{${rule.sources.join(',')}} beside it`);
  }
  return againstBaseline(rule, found);
}

const tests = (config.tests ?? []).map(({ files, why }) => ({ why, re: compile(files) }));

function testProblems(file) {
  if (!isSpec(file)) return [];
  const rule = tests.find((each) => each.re.test(placed(file)));
  const inTests = file.includes('/__tests__/');
  if (rule && !inTests) return [`${file}: belongs in ${folderOf(file)}/__tests__/${nameOf(file)} (${rule.why}).`];
  if (!rule && inTests)
    return [`${file}: belongs beside its source, in ${folderOf(placed(file))}/ (no tests rule covers it).`];
  return [];
}

const problems = [
  ...targets.map(placementProblem).filter(Boolean),
  ...targets.flatMap(roleProblems),
  ...(config.requires ?? []).flatMap(requireProblems),
  ...(config.groups ?? []).flatMap(groupProblems),
  ...(config.forbid ?? []).flatMap(forbidProblems),
  ...(config.pairs ?? []).flatMap(pairProblems),
  ...targets.flatMap(testProblems),
];

if (problems.length > 0) {
  const list = problems.map((problem) => `  - ${problem}`).join('\n');
  console.error(`File layout (structure.config.json):\n${list}`);
  process.exit(1);
}
if (args.length === 0) console.log(`File layout OK (${targets.length} files).`);
