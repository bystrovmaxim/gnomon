// The same read-only entry point runs before a PR and in its unconditional changes job.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { checkApproval } from "./design-system/approval.mjs";
import { discover } from "./design-system/changes.mjs";
import { checkSources } from "./design-system/sources.mjs";

function checkWorkflow(root, problems) {
  const guide = "docs/design-system/review.md";
  const skills = ["maxitor-ui-author", "maxitor-ui-review"];
  function requireLinks(file, targets) {
    const source = readFileSync(join(root,file),"utf8");
    for (const target of targets) {
      if (!source.includes(target)) problems.push(file + " · restore the guidance for " + target + ".");
    }
    return source;
  }
  for (const skill of skills) {
    const files = [".claude", ".cursor", ".dsh"].map(app => app + "/skills/" + skill + "/SKILL.md");
    const copies = files.map(file => requireLinks(file, ["name: " + skill, "description:", guide, "docs/design-system/README.md"]));
    if (new Set(copies).size !== 1) problems.push(files.join(", ") + " · synchronize the three skill files with the shared procedure.");
  }
  for (const file of ["AGENTS.md", ".cursor/rules/spec-kit.mdc"]) requireLinks(file, [guide, ...skills]);
  for (const name of ["spec","plan","tasks"]) requireLinks(".specify/templates/overrides/" + name + "-template.md", [guide]);
  requireLinks(guide, ["rule 72", ...skills]);
}

function check(root, args) {
  if (args.length !== 2 || args[0] !== "--base" || !args[1] || args[1].startsWith("-")) {
    throw Error("Usage: node scripts/check-design-system.mjs --base <git-ref>");
  }
  const state = discover(root,args[1]);
  const problems = state.problems;
  problems.push(...checkSources(root,state));
  checkWorkflow(root, problems);
  let count = 0;
  for (const registration of state.registrations) {
    const result = checkApproval(root, registration);
    problems.push(...result.problems);
    for (const {subject,stage,stateId,viewport,revision} of result.pairs) {
      console.log(registration.path, [subject,stage,stateId,viewport].join("/"), revision);
      count++;
    }
  }
  for (const problem of [...new Set(problems)].sort()) console.error(problem);
  console.log("Design system · " + count + " affected pairs · " + new Set(problems).size + " problems");
  console.log("Manual review · Check visual fidelity, interactions, accessibility and actual maintainer decisions before first use.");
  if (problems.length) process.exitCode = 1;
}

try {
  check(process.cwd(),process.argv.slice(2));
} catch (error) {
  console.error("Design system · " + error.message.replaceAll(process.cwd() + "/", "") + " Restore the required inputs and retry.");
  process.exitCode = 1;
}
