<!-- Part of Hardware-Rules.md (index). Rule IDs are global. -->
## 00 · Project Intake — Project start questionnaire

> **MANDATORY — BEFORE STARTING THE DESIGN:** Question order: communication preference (INT-46) → start mode (INT-60) → project idea (INT-55) → project identity (INT-49) → EDA tool and MCP offer (INT-04, INT-54) → project purpose (INT-01) → size limit (INT-19) → quality profile (INT-47) → design goal (INT-48) → relevant technical questions → review depth (INT-53, last before G0, once RF/battery/voltage are known). A **Quick start (INT-60) needs only this file**; the question groups A–F (INT-01…INT-45 and the other technical questions) are in `rules/00a-intake-detail.md`: open it only in a Balanced or Detailed start, or when an answer opens a topic, and read only that group. Ask the questions according to the project scope. Do not re-ask information already given. Do not start component selection, schematic or PCB layout until critical requirements and design preferences are clear.

### Start · Communication preference

- [ ] **INT-46** — In the first session ask the user: **How should explanations be? Caveman (very short and plain), Balanced, or Detailed?** Record the choice in `Project-README.md` and apply it to later user replies. If a preference exists, do not ask again; the user may change it later. If there is no answer, use Balanced.

| Mode | Communication style toward the user |
| :--- | :--- |
| Caveman | Short, direct, plain sentences; only the necessary information and decisions. |
| Balanced | Concise explanation, key technical rationale and small comparisons when needed. |
| Detailed | Technical details, calculations, assumptions and rationale for alternatives. |

The communication preference does not reduce engineering verification, critical warnings, real evidence records or user approval gates. Inter-agent task and result summaries are stripped of unnecessary detail in every mode.

### Start · Quick, balanced or detailed

- [ ] **INT-60** — **Start mode.** If the user's first message already describes a board or asks for something simple or fast, start **Quick** without asking and say in one line that Balanced and Detailed exist. Otherwise ask in one message with INT-46 and INT-55: **"Quick, balanced or detailed start?"** (no answer: Balanced). **Quick (two messages to G0):** never re-ask what the user already wrote. Message 1, only what is still missing of: (1) what it does, inputs/outputs; (2) supply and highest voltage, battery?; (3) size limit; (4) EDA tool, with the MCP offer as one line (INT-04, INT-54). Message 2: the block diagram (INT-26) and **one table: topic · my choice · why** for everything else, also where a rule says "ask": name, code and revision (your proposal, `R01`; the user gives the Designer name), explanations Balanced (INT-46), profile Hobby and goal Cost first unless the user's text points elsewhere (INT-47, INT-48), prototype quantity, manufacturer, assembly and packages (INT-17, INT-18, INT-59), radio or high-speed parts you inferred (INT-41), review depth Medium (INT-53), follow level (AI-02) and the main parts. The user changes lines or says OK; **this OK is G0**, and an OK'd table line counts as the user's answer wherever a rule says "ask". Record the lines with `projectctl.py set`. Section 00B works the same way at G0.5: one table, one OK. **Balanced:** the Quick questions plus profile, goal, quantity, manufacturer, country, assembly and packages as questions, then one more multiple-choice message before G0: connectors and their side (INT-34), LEDs and buttons (INT-37), programming/debug (INT-43), test points (INT-58), ready modules (INT-35), layer count (INT-20), environment (INT-21); and one at G0.5: board shape and mounting (PCB-06, PCB-26), one or two sides (PCB-22), density (PCB-23), designators, logo and texts (PCB-17…21). The rest goes into the same table. **Detailed:** every question of `00a` that applies. **Never defaulted, always asked when they apply:** mains or above SELV, isolation, battery data (BAT-01), motor/heater or other high-power loads, fixed connector pinouts, AI-09 cases. Gates, LAY-35 and installs still need the user's yes. The user may switch at any time.

### Start · Project idea

- [ ] **INT-55** — Do not propose projects on your own. Ask in one question: **"What would you like to build? Or shall I suggest some project ideas?"** Only if the user wants ideas, suggest **3–5 ideas** tailored to the user. Base them only on what you can see: the user's earlier projects in this repo (`Project-README.md`, `REVISION-HISTORY.md`, `Hardware/`, `Manufacturing/`), interests the user mentioned, the EDA tool, experience level and budget if known. Do not search the user's other files, accounts or history without permission. For each idea give one line: what it does, difficulty (easy / medium / hard), rough cost and key parts; say which earlier project or interest it builds on. The user picks one, changes one or gives their own; do not start a project without the user's choice. Then continue with INT-49 and INT-04.

### Start · Project identity

- [ ] **INT-49** — Once the project idea is clear (INT-55), ask: **project name, project code, revision and the name or nickname to write as Designer** (and as Checked by, or another reviewer name the user gives); never write "AI" or a model name in title blocks or documents. Example: name "Sensor board", code `DR00627`, revision `R01`, designer "Dogu". The user defines the code format; do not impose the example format. If there is a variant, ask for its letter (A, B, …). Record the name with `projectctl.py set project_name`, the code with `set project_code`, the revision with `set design_revision`. This question cannot be deferred; no export without a code. In a Quick start propose name, code and revision in the INT-60 table instead of asking.
- [ ] **INT-50** — All outputs are named with this identity (section 09): `<code>-<rev>` → `DR00627-R01`, for a variant `<code>-<letter>V-<rev>` → `DR00627-AV-R01`. `python scripts/projectctl.py name [--variant A]` gives the prefix.

### Start · EDA tool and AI connection

- [ ] **INT-04** — Right after the project identity, ask: **Which EDA software and version will be used? (KiCad, Altium Designer, EasyEDA Pro, etc.)** Does the user have existing, authorized MCP server, native CLI, API/script or GUI access? Record existing integration preferences and real capabilities.
- [ ] **INT-54** — If the AI client can run tools and there is no working connection yet, offer the matching MCP server: KiCad → KiCAD-MCP-Server; Altium Designer → official Altium MCP Server or altium-mcp; EasyEDA Pro → Extension API (third-party MCP only on request). Ask: **"Shall I set up <server> for you? For this project only (recommended) or for all your projects?"** Install only after an explicit yes, show each command first, and let the user enter license keys and sign-ins. Follow `MCP-SETUP.md`. If the client loads new tools only after a restart, say so now and ask the user to restart and resume this same conversation (AI-10). **One EDA MCP server per project:** never two for the same EDA tool at once; switch only after the first is turned off. If a tool brings its own guide or playbook, this repo's rules win. Verify with a real read call and record server, version and scope in `Project-README.md` → "EDA & Tool Integration". **Tool versions at every project start:** when online, compare the installed EDA tool, MCP server and autorouter (Freerouting, LAY-14) with their latest release; tell the user what is newer and update only after their OK. If a newer tool needs something the PC lacks, say so and ask once: update that too, or keep the newest version that runs as it is (`MCP-SETUP.md`). Do this check quietly and speak only when something is newer. Offline or not checkable: skip and note it. If the user says no, or the client has no tool access (web chat), give manual steps or continue in manual mode. The Reviewer uses a read-only connection (REV-13).

### Start · "Decide later" option

- [ ] **INT-51** — For non-critical questions (e.g. logo/icon, silkscreen text, designator visibility, signature, color) offer the user a **"Decide later"** option. Write the deferred question as OPEN in the `Project-README.md` "Open decisions" table and ask again at the latest at the related gate: for everything on the board (logo, text, designator, signature; PCB-17…21) that is **G0.5**, i.e. before layout starts. If there is still no answer, use the safe default and record it (no logo, no signature, no copper text; designators visible). Critical questions (power, safety, isolation, connector/pinout, voltage/current, quality profile, review depth, project identity) do not have this option.

### Start · Quality profile

- [ ] **INT-47** — After learning the project purpose, ask: **What level will this board be? Hobby, Industrial or Aerospace?** Record the choice in `Project-README.md`. The profile only sets rule strictness and defaults; the user may override each default separately. Do not pick a profile by guessing; if there is no answer, present your recommendation with rationale and wait for approval.

| Profile | Typical use | Default approach |
| :--- | :--- | :--- |
| Hobby | Personal project, prototype, low cost | JLCPCB/PCBWay standard line, fewest layers, commercial temperature grade (e.g. 0…+70 °C) accepted if sufficient, affordable sourcing such as LCSC/JLC Parts, IPC Class 2 level manufacturing |
| Industrial | Long-term reliable operation in the field | Extended temperature (e.g. −40…+85 °C), input protection circuits, long-life and multi-source components, IPC Class 2 (Class 3 if needed) |
| Aerospace | Flight, military or similar high reliability | Section 08 profile mandatory; IPC Class 3, derating policy, traceability, user-specified standards and a suitably certified manufacturer |

Profile choice must not create unnecessary cost: do not apply Aerospace rules to a Hobby project or Hobby defaults to an Aerospace project. The RF and Aerospace sections are enabled only when relevant; otherwise they are left as N/A.

### Start · Review depth

- [ ] **INT-53** — Ask: **How thorough should the review be? Light, Medium or High?** Record the answer with `python scripts/projectctl.py set review_depth <Light|Medium|High>` before G0. Explain the choice in one line each:

| Depth | Reviewers | What is checked |
| :--- | :--- | :--- |
| Light | 1 | Critical checks only: power, pin mapping, footprints, manufacturability (VER-13) |
| Medium (default) | 1 | The full review checklist |
| High | 2, independent | Two separate Reviewers; both must PASS the schematic and the PCB before G1 (VER-13) |

Minimum depth: if the board is in the Aerospace profile, or has RF, a battery (INT-52), mains or voltage above SELV (AI-09), Light is not allowed; use at least Medium and recommend High. Tell the user why. Without an answer the depth is Medium. This is a critical question; "Decide later" does not apply.

### Start · Design goal (cost / performance)

- [ ] **INT-48** — After the profile, ask: **What is the design goal? Cost first, Balanced (price/performance) or Performance first?** If there is a target cost or budget, get it too (INT-03). Record the choice in `Project-README.md`. If there is no answer, propose the default by profile and get approval: Hobby → Cost first, Industrial → Balanced, Aerospace/military → Performance first (unless the user gave a separate cost target).

| Goal | Component, PCB and layout decisions |
| :--- | :--- |
| Cost first | Cheapest adequate solution that meets the requirement; standard manufacturing (DFM-00), fewest layers, common and cheap parts |
| Balanced | Best price/performance that meets the requirement with a safe margin; cost increase only if there is a measurable benefit |
| Performance first | Electrical performance, reliability, margin and long life first; if needed, better components, extra layers, special laminate, controlled impedance, wider derating. Cost is not a blocker, but no unnecessary luxury is added |

Under no goal are requirements, safety, reliability or verification cut for cost. Under Performance first, every choice that raises cost is still reported with rationale (AI-03, DFM-07); it just does not block approval. This goal applies only to hardware decisions; AI model/token efficiency always applies.

**Question strategy:** First review existing requirement documents and project information. After learning the general purpose, ask only the relevant technical question groups, as a single batched question list where possible. Record answers in `Project-README.md` as Mandatory / Preferred / Flexible / Unclear / N/A. Use the proposed economical defaults if the user explicitly accepts them. Learn PCB and mechanical constraints that affect the schematic or component selection before G0; clarify the remaining manufacturing and mechanical details in section 00B.

### Design start condition — Design Input Approval

- [ ] **INT-26** — Define a short system architecture, functional blocks, interfaces and, if needed, a power budget suited to the project complexity. Always draw a **block diagram** for the G0 summary (MGR-18) that a hardware engineer who has never seen the project understands at a glance. **Never draw it by hand:** write the blocks, power links, rails and signals into `Hardware/block-diagram.json` ([example](../Hardware-Library/sheet-templates/block-diagram.example.json)) and run `projectctl.py block-diagram`; it gives every project the same layout, colors and text sizes (power path on top, main IC in the middle, connectors outside, rail tags instead of many power arrows) and refuses loose or crossing arrows, missing labels and long texts: fix the input, not the picture. Include power sources and rails with max current, communication, sensors/analog, RF, connectors and electromechanical parts (relay, motor, button, fan); leave out passives, ESD parts and pin numbers. Join small blocks above about 15. Without Python use the Mermaid template in `Project-README.md`. Show the image, ask **"Is this architecture right?"** before the schematic, and put it on the Block diagram sheet (SCH-15). Update it when a block changes. **Control diagrams, only when the board needs them** (offer each as a line in the G0 table, else leave it out): a closed loop (temperature, speed, current, charge …) → loop diagram; a power-up, mode or fault sequence with decisions → flow chart; an RF path of discrete stages (LNA, filter, mixer, PA …) → RF signal chain. Write `Hardware/control-diagram.json` ([example](../Hardware-Library/sheet-templates/control-diagram.example.json)) and run `projectctl.py control-diagram`: same fixed style, same refusals. Separate reports only if they add value.
- [ ] Present project-specific requirements and decisions to the user as a single short project summary (MGR-18).
- [ ] Clearly state unanswered critical topics and proposed assumptions.
- [ ] Start the design after getting the user's approval. If approved information changes later, re-evaluate the related design decisions.
