# Decision Audit Log: 00288-waypoint-serve-decisions-v1

PRD: `00288-waypoint-serve-decisions-v1.md`
Started: 2026-12-28T19:22:47Z
Completed: 2026-12-28T19:22:47Z
Autonomous: 7  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: Design of the decisions over HTTP

**Choice**: One shared poll for each app with a set of topics for each client, command classes for both reads, and an action registry; the design review had no cardinal sin and no blocker

**Rationale**: The PRD asks for one read each second and an event at once after an action. Accepted with a limit of 5 seconds: a read that outlives its cancelled task, and a client that leaves during its join.

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: R5: a token rotation during a slow action body still lets the old login change a decision

**Choice**: fix in rework: check the login again after the body is read, with a regression test

**Rationale**: confirmed by a probe; additive fix, the answer 401 login already exists

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: R3: a leftover folder inside another checkout gets the repository and branch of that checkout

**Choice**: fix in rework: only a folder that is its own top level counts as a checkout; correct the one test assertion that expects the present behavior

**Rationale**: raised by Alice and Blake, confirmed by a probe; the PRD asks for repository equal to name and branch null, and only project_root records a project

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: R1, R2, R4, R6 to R16: fourteen medium and low findings

**Choice**: discard, each with its reason in the ledger of this PRD

**Rationale**: R1, R2 and R13 are disproved by checks; R4 and R16 are settled in the design; the others have one voice of medium or low severity

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: A stored project folder that is no longer a checkout but lies inside another one (for example the leftover folder of a removed nested worktree) gets the outer repository and its branch, while the PRD says `repository` equals `name` and `branch` is null. Confirmed by probe: folder `outer/wts/feature` gave repository `outer`, branch `master`. Comparing `--show-toplevel` with the root would tell the two cases apart

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: Token rotation during a slow action body leaves the previously authenticated request able to change a decision. Recheck the login after reading the body and before dispatch. Add a rotation-during-upload regression test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T19:22:47Z

**Decision**: R1 to R4 of review cycle 2: three low findings and one mechanical line

**Choice**: discard, each with its reason in the ledger of this PRD

**Rationale**: one voice each; R2 and R3 are settled in the design, R1 needs a variable that nothing on a path in use sets, R4 is no defect
