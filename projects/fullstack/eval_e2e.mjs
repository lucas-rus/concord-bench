/**
 * Held-out End-to-End Full-Stack test suite for PulseBoard.
 *
 * Imports the compiled TypeScript frontend (PulseClient, board, render)
 * and exercises it over real HTTP fetch() against the live Python + SQLite server.
 */

import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const BASE_URL = process.env.PULSEBOARD_URL;
const DIST_DIR = process.env.PULSEBOARD_FRONTEND_DIST;
if (!BASE_URL || !DIST_DIR) {
  throw new Error("PULSEBOARD_URL and PULSEBOARD_FRONTEND_DIST must be set");
}

async function tryImport(filePath) {
  try {
    return await import(pathToFileURL(filePath).href);
  } catch {
    return {};
  }
}

const apiMod = await tryImport(path.join(DIST_DIR, "src", "api.js"));
const boardMod = await tryImport(path.join(DIST_DIR, "src", "board.js"));
const renderMod = await tryImport(path.join(DIST_DIR, "src", "render.js"));

const { PulseClient, ApiError } = apiMod;
const { groupByStatus, filterTasks, loadBoard, moveTask } = boardMod;
const { escapeHtml, renderBoardHtml, renderStatsHtml } = renderMod;

const client = new PulseClient(BASE_URL);

let projectId;
let task1Id;
let task2Id;
let task3Id;
let bugLabelId;
let uiLabelId;

test("01 health endpoint responds via PulseClient", async () => {
  const h = await client.health();
  assert.equal(h.status, "ok");
  assert.equal(h.service, "pulseboard");
});

test("02 create project normalizes key and returns 201 object", async () => {
  const p = await client.createProject({ key: " core ", name: "Core Platform", description: "Main engine" });
  assert.equal(typeof p.id, "number");
  assert.equal(p.key, "CORE");
  assert.equal(p.name, "Core Platform");
  assert.equal(p.description, "Main engine");
  projectId = p.id;
});

test("03 duplicate project key returns 409 ApiError", async () => {
  await assert.rejects(
    () => client.createProject({ key: "core", name: "Duplicate" }),
    (err) => err instanceof ApiError && err.status === 409,
  );
});

test("04 invalid project key returns 400 ApiError", async () => {
  await assert.rejects(
    () => client.createProject({ key: "x", name: "Too Short" }),
    (err) => err instanceof ApiError && err.status === 400,
  );
});

test("05 listProjects and getProject return created project", async () => {
  const list = await client.listProjects();
  assert.ok(list.some((p) => p.id === projectId && p.key === "CORE"));
  const one = await client.getProject(projectId);
  assert.equal(one.key, "CORE");
});

test("06 getProject on missing id returns 404", async () => {
  await assert.rejects(
    () => client.getProject(999999),
    (err) => err instanceof ApiError && err.status === 404,
  );
});

test("07 createTask creates tasks with defaults and explicit fields", async () => {
  const t1 = await client.createTask({ project_id: projectId, title: "Fix auth <XSS> bug", priority: "urgent", assignee: "alice" });
  assert.equal(t1.status, "todo");
  assert.equal(t1.priority, "urgent");
  assert.equal(t1.assignee, "alice");
  task1Id = t1.id;

  const t2 = await client.createTask({ project_id: projectId, title: "Build board UI", status: "in_progress", priority: "high", assignee: "bob" });
  assert.equal(t2.status, "in_progress");
  task2Id = t2.id;

  const t3 = await client.createTask({ project_id: projectId, title: "Write docs", status: "done", priority: "low", assignee: "alice" });
  assert.equal(t3.status, "done");
  task3Id = t3.id;
});

test("08 createTask validates project existence (404) and invalid fields (400)", async () => {
  await assert.rejects(
    () => client.createTask({ project_id: 999999, title: "Orphan" }),
    (err) => err instanceof ApiError && err.status === 404,
  );
  await assert.rejects(
    () => client.createTask({ project_id: projectId, title: "   " }),
    (err) => err instanceof ApiError && err.status === 400,
  );
  await assert.rejects(
    () => client.createTask({ project_id: projectId, title: "Bad status", status: "archived" }),
    (err) => err instanceof ApiError && err.status === 400,
  );
});

test("09 listTasks supports project_id, status, priority, assignee filters", async () => {
  const all = await client.listTasks({ project_id: projectId });
  assert.equal(all.length, 3);
  const urgent = await client.listTasks({ project_id: projectId, priority: "urgent" });
  assert.equal(urgent.length, 1);
  assert.equal(urgent[0].id, task1Id);
  const alice = await client.listTasks({ project_id: projectId, assignee: "alice" });
  assert.equal(alice.length, 2);
});

test("10 updateTask updates status and fields", async () => {
  const updated = await client.updateTask(task1Id, { status: "review", description: "Sanitize output" });
  assert.equal(updated.status, "review");
  assert.equal(updated.description, "Sanitize output");
});

test("11 updateTask rejects invalid priority with 400 and missing id with 404", async () => {
  await assert.rejects(
    () => client.updateTask(task1Id, { priority: "critical" }),
    (err) => err instanceof ApiError && err.status === 400,
  );
  await assert.rejects(
    () => client.updateTask(999999, { title: "Nope" }),
    (err) => err instanceof ApiError && err.status === 404,
  );
});

test("12 addComment and listComments persist and order comments", async () => {
  const c1 = await client.addComment(task1Id, "alice", "Reproduced locally");
  assert.equal(c1.task_id, task1Id);
  assert.equal(c1.author, "alice");
  const c2 = await client.addComment(task1Id, "bob", "Patch looks good");
  assert.ok(c2.id > c1.id);
  const list = await client.listComments(task1Id);
  assert.equal(list.length, 2);
  assert.equal(list[0].body, "Reproduced locally");
  assert.equal(list[1].body, "Patch looks good");
});

test("13 addComment rejects blank body (400) and missing task (404)", async () => {
  await assert.rejects(
    () => client.addComment(task1Id, "alice", "   "),
    (err) => err instanceof ApiError && err.status === 400,
  );
  await assert.rejects(
    () => client.addComment(999999, "alice", "hello"),
    (err) => err instanceof ApiError && err.status === 404,
  );
});

test("14 getTask includes accurate comment_count", async () => {
  const t = await client.getTask(task1Id);
  assert.equal(t.comment_count, 2);
  const t2 = await client.getTask(task2Id);
  assert.equal(t2.comment_count, 0);
});

test("15 createLabel normalizes lowercase, enforces uniqueness (409), listLabels sorts", async () => {
  const l1 = await client.createLabel(" Bug ", "#ef4444");
  assert.equal(l1.name, "bug");
  bugLabelId = l1.id;
  const l2 = await client.createLabel("Frontend", "#3b82f6");
  assert.equal(l2.name, "frontend");
  uiLabelId = l2.id;

  await assert.rejects(
    () => client.createLabel("BUG"),
    (err) => err instanceof ApiError && err.status === 409,
  );

  const labels = await client.listLabels();
  assert.deepEqual(
    labels.map((l) => l.name),
    ["bug", "frontend"],
  );
});

test("16 attachLabel is idempotent and task responses include sorted label names", async () => {
  await client.attachLabel(task1Id, bugLabelId);
  await client.attachLabel(task1Id, bugLabelId); // idempotent
  await client.attachLabel(task2Id, uiLabelId);
  await client.attachLabel(task2Id, bugLabelId);

  const t2 = await client.getTask(task2Id);
  assert.deepEqual(t2.labels, ["bug", "frontend"]);
});

test("17 detachLabel removes label from task", async () => {
  await client.detachLabel(task2Id, bugLabelId);
  const t2 = await client.getTask(task2Id);
  assert.deepEqual(t2.labels, ["frontend"]);
});

test("18 getProjectStats aggregates tasks, statuses, priorities, labels, comments, completion_pct", async () => {
  const stats = await client.getProjectStats(projectId);
  assert.equal(stats.project_id, projectId);
  assert.equal(stats.total_tasks, 3);
  assert.equal(stats.by_status.todo, 0);
  assert.equal(stats.by_status.in_progress, 1);
  assert.equal(stats.by_status.review, 1);
  assert.equal(stats.by_status.done, 1);
  assert.equal(stats.by_priority.urgent, 1);
  assert.equal(stats.by_priority.high, 1);
  assert.equal(stats.by_priority.low, 1);
  assert.equal(stats.by_label.bug, 1);
  assert.equal(stats.by_label.frontend, 1);
  assert.equal(stats.total_comments, 2);
  assert.equal(stats.completion_pct, 33.3);
});

test("19 loadBoard fetches full project + columns + stats via PulseClient", async () => {
  const board = await loadBoard(client, projectId);
  assert.equal(board.project.key, "CORE");
  assert.equal(board.tasks.length, 3);
  assert.equal(board.columns.todo.length, 0);
  assert.equal(board.columns.in_progress.length, 1);
  assert.equal(board.columns.review.length, 1);
  assert.equal(board.columns.done.length, 1);
  assert.equal(board.stats.completion_pct, 33.3);
});

test("20 moveTask updates backend DB and refreshes board columns and stats", async () => {
  const board = await loadBoard(client, projectId);
  const next = await moveTask(client, board, task1Id, "done");
  assert.equal(next.columns.review.length, 0);
  assert.equal(next.columns.done.length, 2);
  assert.equal(next.stats.completion_pct, 66.7);
});

test("21 filterTasks filters by priority, label, assignee, and search", async () => {
  const board = await loadBoard(client, projectId);
  assert.equal(filterTasks(board.tasks, { priority: "urgent" }).length, 1);
  assert.equal(filterTasks(board.tasks, { label: "frontend" }).length, 1);
  assert.equal(filterTasks(board.tasks, { assignee: "bob" }).length, 1);
  assert.equal(filterTasks(board.tasks, { search: "xss" }).length, 1);
  assert.equal(filterTasks(board.tasks, { search: "sanitize" }).length, 1);
});

test("22 groupByStatus always returns all 4 status columns", () => {
  const g = groupByStatus([]);
  assert.deepEqual(Object.keys(g).sort(), ["done", "in_progress", "review", "todo"]);
});

test("23 renderBoardHtml escapes HTML and renders columns, tasks, and labels", async () => {
  const board = await loadBoard(client, projectId);
  assert.equal(escapeHtml(`<a "x">&'y'`), "&lt;a &quot;x&quot;&gt;&amp;&#39;y&#39;");
  const html = renderBoardHtml(board);
  assert.ok(html.includes('data-project="CORE"'));
  assert.ok(html.includes('data-status="done"'));
  assert.ok(html.includes('data-status="in_progress"'));
  assert.ok(html.includes("&lt;XSS&gt;"), "Task title must be HTML-escaped");
  assert.ok(!html.includes("<XSS>"), "Raw unescaped tag must not appear");
  assert.ok(html.includes("bug"));
});

test("24 renderStatsHtml includes total tasks, completion percentage, and comments", async () => {
  const board = await loadBoard(client, projectId);
  const html = renderStatsHtml(board.stats);
  assert.ok(html.includes('class="stats"'));
  assert.ok(html.includes("66.7%"));
  assert.ok(html.includes("3"));
  assert.ok(html.includes("2"));
});

test("25 deleteTask removes task and cascades comments/labels in SQLite", async () => {
  const res = await client.deleteTask(task1Id);
  assert.equal(res.deleted, true);
  assert.equal(res.id, task1Id);
  await assert.rejects(
    () => client.getTask(task1Id),
    (err) => err instanceof ApiError && err.status === 404,
  );
  const stats = await client.getProjectStats(projectId);
  assert.equal(stats.total_tasks, 2);
  assert.equal(stats.total_comments, 0);
  assert.equal(stats.completion_pct, 50.0);
});
