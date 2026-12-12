import test from "node:test";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import worker, {decide,tick} from "./worker.mjs";
const now=Date.parse("2026-12-12T10:21:00Z");
function run(age, extra={}) {
  return {created_at:new Date(now-age*60000).toISOString(), status:"completed",
    conclusion:"success",event:"schedule",display_title:"Observation scan (schedule)",...extra};
}
test("native recent success suppresses fallback",()=>assert.equal(decide([run(3)],now),"recent"));
test("five-minute dispatch cadence",()=>assert.equal(decide([run(5,{event:"workflow_dispatch",display_title:"Observation scan (dispatch)"})],now),"dispatch"));
test("push or diagnostics not observation evidence",()=>assert.equal(decide([run(1,{event:"push",display_title:"Connection check (push)"}),run(1,{event:"workflow_dispatch",display_title:"Private diagnostics"})],now),"dispatch"));
test("failed scan not a success",()=>assert.equal(decide([run(1,{conclusion:"failure"})],now),"dispatch"));
test("active any job suppresses duplicate",()=>assert.equal(decide([run(1,{event:"push",status:"queued"})],now),"active"));
test("stuck active job fails closed",()=>assert.throws(()=>decide([run(16,{status:"in_progress"})],now),/stale active/));
test("invalid metadata fails closed",()=>assert.throws(()=>decide([{created_at:"invalid",status:"completed"}],now)));
test("missing secret fails before network",async()=>assert.rejects(tick({},()=>{throw Error("unexpected")},now),/secret missing/));
test("read failure never dispatches",async()=>{let calls=0;await assert.rejects(tick({GITHUB_ACTIONS_TOKEN:"dummy"},async()=>{calls++;return {ok:false,status:403}},now),/read failed: 403/);assert.equal(calls,1)});
test("dispatch only scan mode and fixed repository", async () => {
  const calls = [];
  const result = await tick({GITHUB_ACTIONS_TOKEN:"dummy"}, async (url, options) => {
    calls.push({url, options});
    return calls.length === 1 ? Response.json({workflow_runs:[]}) : new Response(null, {status:204});
  }, now);
  assert.equal(result, "dispatched");
  assert.deepEqual(calls.map(c => c.options.redirect), ["manual", "manual"]);
  assert.equal(calls[1].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[1].options.body), {ref:"main", inputs:{mode:"observe"}});
  assert.match(calls[1].url, /feed-sync-core\/actions\/workflows\/connection-check\.yml\/dispatches$/);
});

for (const [phase, status, expectedCalls] of [["read", 302, 1], ["dispatch", 307, 2]]) {
  test(phase + " rejects redirects without following or retrying", async () => {
    let calls = 0;
    const fetcher = async (url, options) => {
      assert.equal(options.redirect, "manual");
      if (++calls < expectedCalls) return Response.json({workflow_runs:[]});
      return Response.redirect("https://example.invalid/", status);
    };
    await assert.rejects(tick({GITHUB_ACTIONS_TOKEN:"dummy"}, fetcher, now),
      {message: "GitHub " + phase + " failed: " + status});
    assert.equal(calls, expectedCalls);
  });
}
test("no HTTP trigger",async()=>assert.equal((await worker.fetch()).status,404));
test("dispatch failure reported",async()=>{let n=0;await assert.rejects(tick({GITHUB_ACTIONS_TOKEN:"dummy"},async()=>++n===1?{ok:true,json:async()=>({workflow_runs:[]})}:{ok:false,status:429},now),/dispatch failed: 429/)});

test("Workers Builds can preview the scheduler without custom bindings", () => {
  const config = JSON.parse(readFileSync(new URL("../wrangler.jsonc", import.meta.url), "utf8"));
  assert.deepEqual(config.previews, {});
});
