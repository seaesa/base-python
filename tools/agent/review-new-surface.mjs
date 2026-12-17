#!/usr/bin/env node
// Claude Code Stop hook: before an agent finishes, list the new surface its uncommitted change adds
// (API routes and query params, source files, package exports, constants). Exit 2 sends the list
// back once, so the agent reuses what exists or tells the user which existing piece it checked and
// why it did not fit ("One way per feature" in AGENTS.md). A second stop in the same turn passes.
// Routes come from the committed openapi.json (refresh it with `mise run openapi`).
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const OPENAPI = 'openapi.json';
const SOURCE_FILE = /^src\/.*\.py$/;
const IGNORED_FILE = /\.spec\.ts$|\/generated\//;
const EXPORT_LINE = /^\+(?:async )?(?:def|class) ([A-Za-z]\w*)/;
const CONSTANT_LINE = /^\+()([A-Z][A-Z0-9_]+)(?:: [^=]+)? =/;

const git = (...args) => {
  try {
    return execFileSync('git', args, { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  } catch {
    return '';
  }
};

/** Every path and query parameter of an OpenAPI document, as `GET /path ?param`. */
function apiSurface(text) {
  const out = new Set();
  if (!text) return out;
  for (const [route, ops] of Object.entries(JSON.parse(text).paths ?? {})) {
    for (const [method, op] of Object.entries(ops)) {
      out.add(`${method.toUpperCase()} ${route}`);
      for (const p of op.parameters ?? []) out.add(`${method.toUpperCase()} ${route} ?${p.name}`);
    }
  }
  return out;
}

function openApiFindings() {
  if (!existsSync(OPENAPI)) return [];
  const before = apiSurface(git('show', `HEAD:${OPENAPI}`));
  const now = apiSurface(readFileSync(OPENAPI, 'utf8'));
  return [...now].filter((entry) => !before.has(entry)).map((entry) => `API: ${entry}`);
}

function newFiles() {
  const files = [
    ...git('ls-files', '--others', '--exclude-standard').split('\n'),
    ...git('diff', 'HEAD', '--name-only', '--diff-filter=A').split('\n'),
  ];
  return [...new Set(files)]
    .filter((file) => SOURCE_FILE.test(file) && !IGNORED_FILE.test(file))
    .map((file) => `New file: ${file}`);
}

/** One finding for an added line, or null. */
function lineFinding(file, line) {
  const exported = EXPORT_LINE.exec(line);
  if (exported) return `Public name: ${file}: ${exported[1]}`;
  const constant = CONSTANT_LINE.exec(line);
  if (constant) return `Constant: ${file}: ${constant[2]}`;
  return null;
}

function diffFindings() {
  const diff = git('diff', 'HEAD', '-U0', '--', ':(glob)src/**');
  const findings = [];
  let file = '';
  for (const line of diff.split('\n')) {
    if (line.startsWith('+++ b/')) file = line.slice('+++ b/'.length);
    else if (!IGNORED_FILE.test(file)) {
      const finding = lineFinding(file, line);
      if (finding) findings.push(finding);
    }
  }
  return findings;
}

const input = JSON.parse(readFileSync(0, 'utf8') || '{}');
if (input.stop_hook_active) process.exit(0);
process.chdir(process.env.CLAUDE_PROJECT_DIR ?? '.');

/** What this session was already told, kept in the git dir so a turn only hears what is new. */
const seenFile = () => {
  const id = String(input.session_id ?? '').replaceAll(/[^\w-]/g, '');
  if (!id) return null;
  const dir = path.join(git('rev-parse', '--git-dir').trim(), 'claude-surface');
  mkdirSync(dir, { recursive: true });
  return path.join(dir, `${id}.json`);
};

const seenPath = seenFile();
const seen = new Set(seenPath && existsSync(seenPath) ? JSON.parse(readFileSync(seenPath, 'utf8')) : []);
const all = [...new Set([...openApiFindings(), ...newFiles(), ...diffFindings()])];
const findings = all.filter((item) => !seen.has(item));
if (findings.length === 0) process.exit(0);
if (seenPath) writeFileSync(seenPath, JSON.stringify([...seen, ...findings]));
const list = findings.map((item) => `  - ${item}`).join('\n');
process.stderr.write(
  `This change adds new surface:\n${list}\n\n` +
    'For each item, reuse what already exists (an existing route, filter, hook, component, ' +
    'constant) or, in your reply, name the existing piece you checked and why it could not do ' +
    'the job. See "One way per feature" in AGENTS.md.\n',
);
process.exit(2);
