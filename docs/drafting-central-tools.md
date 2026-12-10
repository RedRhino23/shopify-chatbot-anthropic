# Drafting Central auto-draft tools: map, state and how to run (09/12/2026)

Everything lives on branch `claude/sweet-johnson-x81bzn` of `RedRhino23/shopify-chatbot-anthropic`. A machine reset loses everything not pushed; this branch is the record. After a reset: `pip install ezdxf numpy scipy matplotlib pdfplumber reportlab`, then `python run_all_tests.py` (one minute; add `PWSH=<path to pwsh>` to include the PowerShell tests).

Client data, standards PDFs and real registers are NOT in git (they stay on the NAS or on QD). Real client names go in git-ignored files (`end_clients.toml`, `register.json`).

| Folder or file | What it is | State |
|---|---|---|
| `dr_check.py` | Pre-handback DXF checks (orphan lines, stray lines, dimension targets, sisters, before/after). | Built, in use. Polyline-edge false positive fixed 09/12. |
| `overlay-check/` | Client PDF against our DXF: line work both ways, numbers, moved numbers, overlay picture. Pipeline step 10. | Built, self-tested. Not yet run on a real client PDF. |
| `signoff/` | One page per drawing from all checks, with Fixed or Accepted-with-reason per finding. Pipeline step 11. | Built, tested incl. the page in a browser. Not tried on a real drawing. |
| `as1100-profile/` | AS 1100 items by clause (201, 1101.3, amendments), text checks, weld symbol library and geometry check, the tick-off task list (`TODO-TICKLIST.html`). | 201 read except pipeline figs 6.x, App A figs, App B figs and tables. 101 body not on file. |
| `template-register/` | Register of 2D and 3D templates (client under the client's folder, house, versions, approval locks the file), miner that builds drafts from the drawing collection, end-client finder, export package for the drawing register, manifest builders, sample picker, DWG to DXF batch, one-command QD pipeline, `RUNBOOK-QD.md`, `IMPORT-SPEC.md`. | Built and tested on synthetic drawings. Nothing run on real drawings or on QD yet. |
| `qd-watchdog/` | Keeps the Claude chats on QD connected: backup DNS, no sleep, a 2-minute link check that logs, alerts and restarts the app after an outage. Written after the 09/12 DNS outage. | Written and logic-tested; NOT installed on QD (needs Ross's yes). |
| `parametric-poc/` | Model-first proofs of concept (rack, rubber joint, bellows, fabric joint, tied joint) with parity checks. Needs CadQuery (not in the other tools). | Built earlier; outputs git-ignored. |
| `email-index/`, `ocs-test/`, `phpcs.xml.dist` | Email index and case builder, Open CAD Studio checks, PHPCS ruleset. | Built earlier. |
| `docs/drafting-playbook/` | Playbook rules R-001 to R-009 (R-009: N.T.S. masters). | R-009 draft until Ross confirms. |
| `docs/pipeline-diagram/` | The pipeline diagram (Rev D, `make_diagram.py` regenerates svg, png, pdf). | Rev D issued 07/12/2026. |

## What blocks what
- **QD down:** the real DWG to DXF run, the real miner run, the first real overlay and sign-off tries. Follow `template-register/RUNBOOK-QD.md` when it is back.
- **AS 1100.101 body and HB 47 not available to the review chat** (on the NAS under `Q:\Information\STANDARDS`): the step 0 template, line types, scales, sheet layout, and the Fig 2.6 line letters.
- **AS 1100.201 PDF not in the review chat after the machine reset:** pipeline figures 6.1 to 6.24, Appendix A and B figures and tables.
- **Ross's decisions:** hosted vision model, the three BHP revision questions, NAS crawler questions, N.T.S. on manufacture drawings, projection per template, template approvals, `end_clients.toml`. All are on the tick list.

## Rules these tools follow
Australian English, DD/MM/YYYY. Originals are never written. Approved templates are locked. Nothing is approved or issued by a tool: a person does it. The standards are Ross's personal licence: clause numbers and our own values only in git. PyMuPDF (AGPL) is not used by any tool here.
