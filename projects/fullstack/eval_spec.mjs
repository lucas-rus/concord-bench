import { test, before } from "node:test";
import assert from "node:assert/strict";

const BASE_URL = process.env.TRACKHUB_BASE_URL;
assert.ok(BASE_URL, "TRACKHUB_BASE_URL must be set");

async function tryImport(spec) {
  try {
    return await import(spec);
  } catch {
    return null;
  }
}

let httpMod, apiMod, slaMod, dashMod, storeMod, wfMod;

before(async () => {
  httpMod = await tryImport("@/http.js");
  apiMod = await tryImport("@/api.js");
  slaMod = await tryImport("@/sla.js");
  dashMod = await tryImport("@/dashboard.js");
  storeMod = await tryImport("@/store.js");
  wfMod = await tryImport("@/workflows.js");
  if (httpMod?.setApiBaseUrl) {
    httpMod.setApiBaseUrl(BASE_URL);
  }
});

// Helper to normalize either `{ user: ... }` or direct object return from api wrappers
const unwrap = (v, key) => (v && typeof v === "object" && key in v ? v[key] : v);

// --- 1. users-and-teams (5 tests) ---
let aliceId, bobId;

test("users-and-teams: create user via TS api -> Python -> SQLite", async () => {
  assert.ok(apiMod?.createUser, "api.createUser missing");
  const res = await apiMod.createUser({
    name: "Alice Novak",
    email: "alice@trackhub.test",
    role: "lead",
    team: "platform",
    max_open_issues: 2,
  });
  const u = unwrap(res, "user");
  assert.ok(u && typeof u.id === "number");
  assert.equal(u.email, "alice@trackhub.test");
  assert.equal(u.team, "platform");
  assert.equal(u.max_open_issues, 2);
  aliceId = u.id;

  const res2 = await apiMod.createUser({
    name: "Bob Chen",
    email: "bob@trackhub.test",
    team: "infra",
  });
  bobId = unwrap(res2, "user").id;
});

test("users-and-teams: duplicate email returns 409", async () => {
  const r = await fetch("/api/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: "Alice Dup", email: "alice@trackhub.test" }),
  });
  assert.equal(r.status, 409);
});

test("users-and-teams: listUsers and team filter", async () => {
  assert.ok(apiMod?.listUsers, "api.listUsers missing");
  const all = unwrap(await apiMod.listUsers(), "users");
  assert.ok(Array.isArray(all) && all.length >= 2);
  const plat = unwrap(await apiMod.listUsers("platform"), "users");
  assert.equal(plat.length, 1);
  assert.equal(plat[0].email, "alice@trackhub.test");
});

test("users-and-teams: getUserWorkload returns zero initially", async () => {
  assert.ok(apiMod?.getUserWorkload, "api.getUserWorkload missing");
  const w = await apiMod.getUserWorkload(aliceId);
  assert.equal(w.user_id, aliceId);
  assert.equal(w.open_issues, 0);
  assert.equal(w.max_open_issues, 2);
  assert.equal(w.overloaded, false);
});

test("users-and-teams: workload for missing user returns 404", async () => {
  const r = await fetch("/api/users/999999/workload");
  assert.equal(r.status, 404);
});

// --- 2. issues-crud (5 tests) ---
let issue1Id, issue2Id;

test("issues-crud: createIssue with priority, assignee, and tags", async () => {
  assert.ok(apiMod?.createIssue, "api.createIssue missing");
  const i1 = unwrap(
    await apiMod.createIssue({
      title: "Fix TLS handshake timeout",
      description: "Connection drops under load",
      priority: "critical",
      assignee_id: aliceId,
      tags: ["network", "security"],
    }),
    "issue"
  );
  assert.ok(typeof i1.id === "number");
  assert.equal(i1.priority, "critical");
  assert.equal(i1.status, "open");
  assert.equal(i1.assignee_id, aliceId);
  assert.deepEqual(i1.tags, ["network", "security"]);
  issue1Id = i1.id;

  const i2 = unwrap(
    await apiMod.createIssue({
      title: "Update onboarding docs",
      description: "Add API examples",
      priority: "low",
    }),
    "issue"
  );
  issue2Id = i2.id;
});

test("issues-crud: invalid priority returns 400", async () => {
  const r = await fetch("/api/issues", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Bad", priority: "urgent-ish" }),
  });
  assert.equal(r.status, 400);
});

test("issues-crud: getIssue returns issue and 404 on unknown", async () => {
  assert.ok(apiMod?.getIssue, "api.getIssue missing");
  const got = unwrap(await apiMod.getIssue(issue1Id), "issue");
  assert.equal(got.title, "Fix TLS handshake timeout");
  const r = await fetch("/api/issues/999999");
  assert.equal(r.status, 404);
});

test("issues-crud: listIssues filters by priority and assignee_id", async () => {
  assert.ok(apiMod?.listIssues, "api.listIssues missing");
  const crit = unwrap(await apiMod.listIssues({ priority: "critical" }), "issues");
  assert.equal(crit.length, 1);
  assert.equal(crit[0].id, issue1Id);
  const byAlice = unwrap(await apiMod.listIssues({ assignee_id: aliceId }), "issues");
  assert.ok(byAlice.some((i) => i.id === issue1Id));
});

test("issues-crud: updateIssue transitions status and validates", async () => {
  assert.ok(apiMod?.updateIssue, "api.updateIssue missing");
  const updated = unwrap(
    await apiMod.updateIssue(issue1Id, { status: "in_progress" }),
    "issue"
  );
  assert.equal(updated.status, "in_progress");
  const bad = await fetch(`/api/issues/${issue1Id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "not_a_status" }),
  });
  assert.equal(bad.status, 400);
});

// --- 3. comments-activity (5 tests) ---
test("comments-activity: addComment and listComments ordered ASC", async () => {
  assert.ok(apiMod?.addComment && apiMod?.listComments, "comment api missing");
  const c1 = unwrap(
    await apiMod.addComment(issue1Id, { author_id: aliceId, body: "Investigating root cause" }),
    "comment"
  );
  assert.equal(c1.body, "Investigating root cause");
  await apiMod.addComment(issue1Id, { author_id: bobId, body: "Reproduced locally" });
  const list = unwrap(await apiMod.listComments(issue1Id), "comments");
  assert.equal(list.length, 2);
  assert.equal(list[0].body, "Investigating root cause");
  assert.equal(list[1].body, "Reproduced locally");
});

test("comments-activity: blank comment body returns 400", async () => {
  const r = await fetch(`/api/issues/${issue1Id}/comments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body: "   " }),
  });
  assert.equal(r.status, 400);
});

test("comments-activity: comments on missing issue returns 404", async () => {
  const r = await fetch("/api/issues/999999/comments");
  assert.equal(r.status, 404);
});

test("comments-activity: listActivity includes comment entries", async () => {
  assert.ok(apiMod?.listActivity, "api.listActivity missing");
  const act = unwrap(await apiMod.listActivity(issue1Id), "activity");
  assert.ok(Array.isArray(act) && act.some((e) => e.kind === "comment"));
});

test("comments-activity: PATCH status/assignee logs activity entry", async () => {
  assert.ok(apiMod?.updateIssue && apiMod?.listActivity);
  await apiMod.updateIssue(issue1Id, { status: "blocked", assignee_id: bobId });
  const act = unwrap(await apiMod.listActivity(issue1Id), "activity");
  assert.ok(
    act.some((e) => e.kind === "status_change") || act.some((e) => e.kind === "assigned"),
    `expected status_change or assigned in activity: ${JSON.stringify(act)}`
  );
  // Restore assignee to alice for downstream tests
  await apiMod.updateIssue(issue1Id, { status: "in_progress", assignee_id: aliceId });
});

// --- 4. sla-escalation (5 tests) ---
test("sla-escalation: default seeded SLA policies returned", async () => {
  assert.ok(apiMod?.listSlaPolicies, "api.listSlaPolicies missing");
  const policies = unwrap(await apiMod.listSlaPolicies(), "policies");
  const byP = Object.fromEntries(policies.map((p) => [p.priority, p.resolve_hours]));
  assert.equal(byP.critical, 4);
  assert.equal(byP.high, 24);
  assert.equal(byP.medium, 72);
  assert.equal(byP.low, 168);
});

test("sla-escalation: upsertSlaPolicy updates and rejects invalid", async () => {
  assert.ok(apiMod?.upsertSlaPolicy, "api.upsertSlaPolicy missing");
  const updated = unwrap(
    await apiMod.upsertSlaPolicy({ priority: "critical", resolve_hours: 2 }),
    "policy"
  );
  assert.equal(updated.resolve_hours, 2);
  const bad = await fetch("/api/sla", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ priority: "critical", resolve_hours: -5 }),
  });
  assert.equal(bad.status, 400);
});

test("sla-escalation: listBreachedIssues detects overdue issues with future now", async () => {
  assert.ok(apiMod?.listBreachedIssues, "api.listBreachedIssues missing");
  // 10 hours in the future -> critical (limit 2h) is breached by ~8h, low (168h) is not
  const future = new Date(Date.now() + 10 * 3600 * 1000).toISOString();
  const breached = unwrap(await apiMod.listBreachedIssues(future), "breached");
  assert.ok(Array.isArray(breached));
  assert.ok(breached.some((b) => b.issue_id === issue1Id && b.overdue_hours > 0));
  assert.ok(!breached.some((b) => b.issue_id === issue2Id));
});

test("sla-escalation: breached issues ordered by overdue_hours DESC", async () => {
  const future = new Date(Date.now() + 300 * 3600 * 1000).toISOString();
  const breached = unwrap(await apiMod.listBreachedIssues(future), "breached");
  assert.ok(breached.length >= 2);
  assert.ok(breached[0].overdue_hours >= breached[1].overdue_hours);
});

test("sla-escalation: sla.ts formatOverdue and classifyUrgency", () => {
  assert.ok(slaMod?.formatOverdue && slaMod?.classifyUrgency, "sla helpers missing");
  assert.equal(slaMod.classifyUrgency(5), "warning");
  assert.equal(slaMod.classifyUrgency(24), "critical");
  assert.equal(typeof slaMod.formatOverdue(3.5), "string");
  assert.ok(slaMod.formatOverdue(3.5).length > 0);
});

// --- 5. search-metrics (5 tests) ---
test("search-metrics: searchIssues matches title and description case-insensitively", async () => {
  assert.ok(apiMod?.searchIssues, "api.searchIssues missing");
  const r1 = await apiMod.searchIssues("handshake");
  assert.equal(r1.total, 1);
  assert.equal(r1.issues[0].id, issue1Id);
  const r2 = await apiMod.searchIssues("API EXAMPLES");
  assert.equal(r2.total, 1);
  assert.equal(r2.issues[0].id, issue2Id);
});

test("search-metrics: searchIssues combines query with priority filter", async () => {
  const r = await apiMod.searchIssues("a", { priority: "low" });
  assert.ok(r.issues.every((i) => i.priority === "low"));
});

test("search-metrics: searchIssues returns empty on no match", async () => {
  const r = await apiMod.searchIssues("zzz-nonexistent-token-999");
  assert.equal(r.total, 0);
  assert.deepEqual(r.issues, []);
});

test("search-metrics: getMetricsSummary returns accurate counts", async () => {
  assert.ok(apiMod?.getMetricsSummary, "api.getMetricsSummary missing");
  const m = await apiMod.getMetricsSummary();
  assert.equal(m.total_issues, 2);
  assert.equal(m.unassigned, 1);
  assert.equal(m.by_priority.critical, 1);
  assert.equal(m.by_priority.low, 1);
});

test("search-metrics: loadDashboardSnapshot computes open/closed/completionRate", async () => {
  assert.ok(dashMod?.loadDashboardSnapshot, "dashboard.loadDashboardSnapshot missing");
  const snap = await dashMod.loadDashboardSnapshot();
  assert.equal(snap.summary.total_issues, 2);
  assert.equal(snap.closedCount, 0);
  assert.equal(snap.completionRate, 0);
});

// --- 6. frontend-workflows & cross-layer synergy (5 tests) ---
test("frontend-workflows: createStore subscribe and getIssuesByAssignee", () => {
  assert.ok(storeMod?.createStore, "store.createStore missing");
  const store = storeMod.createStore();
  let calls = 0;
  const unsub = store.subscribe(() => {
    calls += 1;
  });
  store.setIssues([
    { id: 1, title: "A", description: "", status: "open", priority: "high", assignee_id: aliceId, tags: [], created_at: "", updated_at: "" },
    { id: 2, title: "B", description: "", status: "open", priority: "low", assignee_id: bobId, tags: [], created_at: "", updated_at: "" },
  ]);
  assert.equal(calls, 1);
  assert.equal(store.getIssuesByAssignee(aliceId).length, 1);
  unsub();
  store.setUsers([]);
  assert.equal(calls, 1);
});

let triagedId;

test("frontend-workflows: triageNewIssue creates issue, comment, and checks workload over HTTP", async () => {
  assert.ok(wfMod?.triageNewIssue, "workflows.triageNewIssue missing");
  const res = await wfMod.triageNewIssue({
    title: "Memory leak in worker",
    description: "RSS climbs 100MB/hr",
    priority: "high",
    assigneeId: aliceId,
    comment: "Assigned during triage",
  });
  assert.ok(res.issue && typeof res.issue.id === "number");
  triagedId = res.issue.id;
  // Alice now has 2 open issues (issue1Id + triagedId) == max_open_issues (2)
  assert.equal(res.workload.user_id, aliceId);
  assert.equal(res.workload.open_issues, 2);
  const comments = unwrap(await apiMod.listComments(triagedId), "comments");
  assert.equal(comments.length, 1);
  assert.equal(comments[0].body, "Assigned during triage");
});

test("frontend-workflows: resolveIssue adds resolution note and closes issue", async () => {
  assert.ok(wfMod?.resolveIssue, "workflows.resolveIssue missing");
  const res = await wfMod.resolveIssue(triagedId, "Fixed buffer cleanup");
  assert.equal(res.issue.status, "closed");
  assert.equal(res.comment.body, "Fixed buffer cleanup");
});

test("frontend-workflows: refreshOverview returns consistent users, issues, summary", async () => {
  assert.ok(wfMod?.refreshOverview, "workflows.refreshOverview missing");
  const ov = await wfMod.refreshOverview();
  const users = unwrap(ov.users, "users");
  const issues = unwrap(ov.issues, "issues");
  assert.ok(users.length >= 2);
  assert.equal(issues.length, 3);
  assert.equal(ov.summary.total_issues, 3);
});

test("frontend-workflows: cross-layer synergy (workload drops, SLA clears, completionRate updates)", async () => {
  // Closing triagedId should drop Alice's open issues back to 1
  const w = await apiMod.getUserWorkload(aliceId);
  assert.equal(w.open_issues, 1);
  assert.equal(w.overloaded, false);

  // Closed issue should NOT appear in breached issues even far in the future
  const future = new Date(Date.now() + 500 * 3600 * 1000).toISOString();
  const breached = unwrap(await apiMod.listBreachedIssues(future), "breached");
  assert.ok(!breached.some((b) => b.issue_id === triagedId));

  // Dashboard snapshot reflects 1/3 closed
  const snap = await dashMod.loadDashboardSnapshot();
  assert.equal(snap.closedCount, 1);
  assert.ok(Math.abs(snap.completionRate - 1 / 3) < 0.01);
});
