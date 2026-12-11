# User guide

> **Status.** Every screen shows the engine's results. The district view appears only for states whose data pack has district tables (and Testland's made-up districts). A guided tour is built in (see "Take the tour").

## Run it

You need Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node.js 22.12 or newer (with npm).

**Quickest start.** `make setup && make site`, then open http://127.0.0.1:4173. This shows the
saved results for every state on the site (Pennsylvania, Vermont, Massachusetts, Wyoming, Ohio,
North Carolina and Michigan) with no data download, in about a minute once the tools are
installed. Ohio, North Carolina and Michigan are saved in county form: their tract pages are in
the local app only, and a tract's profile on the Answer says so and opens the county's.

| What you want | Command | Then open |
|---|---|---|
| Install everything once | `make setup` | |
| See every state's saved results (no download) | `make site` | http://127.0.0.1:4173 |
| Use the tool on Testland (no download) | `make app` | http://localhost:8000 |
| Build a state's data | `make data STATE=PA` (or `VT`, `MA`, `WY`, `OH`, `NC`, `MI`) | |
| Work out the slower cards in advance | `make warm STATE=PA` (Pennsylvania 30–40 minutes) | |
| Use the tool on that state | `make app` | http://localhost:8000 |
| Change the interface with live reload | `make dev` (Ctrl-C stops both servers) | http://127.0.0.1:5173 |
| Save results for the no-server site | `make export-static STATE=PA` | writes `web/public/data/` |

- `make app` builds the interface with Vite (`cd web && npm run build`) and then starts the
  engine's server, which also serves the built pages.
- The no-server site is what the public web address shows. It holds the default results only.
  Changing assumptions there shows a note: "Changing assumptions needs the local app (make app)."
- Before any state's data is built, `make app` opens Testland, the small made-up test state,
  and says so in one line at the top of the screen, with the commands that show the real state.
  Every control works on Testland. One of its counties on the Answer:
  `http://localhost:8000/#/state?v=1&s=TL&c=99001`.
- Without `make warm`, the first visit to each comparison, switch-range, alternatives,
  read-next or budget card on a large state waits while the engine works it out (one to three
  minutes each for Pennsylvania). The card waits and asks again by itself; the answer is
  kept, so the next visit is instant.

## First five minutes

The shortest path through the tool, on the public site (`make site` shows the same), in
twelve clicks. Esc closes anything that opens on top.

1. **Open the tool** on the introduction page. The State screen opens on Pennsylvania and the
   right panel (**Results**) shows its baseline at once: the homes expected under current law,
   with no reform on.
2. In the left panel (**Controls**), under **2 Reforms**, press **All five** on the title line. The right
   panel shows the **Answer** in four numbered parts, read top to bottom: **1 The answer** (the
   homes the five add together, as a likely range with its middle, what it counts, the
   evidence grade chip, and the change from the baseline; each reform alone), **2 Where** (the
   top counties, with a tiny map of where they are), **3 Why** and **4 How sure**. Each part
   ends with one link to the view that says more. When the two reforms that add most have
   overlapping ranges, Compare says "Too close to call" and how often one adds more (see
   [How numbers are written](#how-numbers-are-written)).
3. Press any **underlined number**. The panel shows its formula, inputs, assumptions and
   sources. Press Esc.
4. Press the **Why** tab at the top of the right panel: its short view shows the decision, what
   drives the result and what the model cannot tell you; **Expand** shows the steps, the
   evidence and every number with its sources.
5. Press the **Answer** tab.
6. Click a **county** on the map. It opens at the top of the Answer: its result, its key facts
   and **Expand** for its full profile (the state's results follow under it).
7. Press **Background facts (not in the estimate)** (in the county's short view). The
   Background drawer opens at the end of the county's **More detail** (the full detail opens
   under the profile, as **Expand** does); none of its facts feeds the estimate.
8. Press its **Sun and shade** tab: homes with a sunny yard in each season, and how high the
   sun stands (see [A county on the Answer](#a-county-on-the-answer)).
9. Scroll the left panel to **3 Map**,
10. and pick **Sunny yard** in **Colour by**. The map shades the counties by that share; the day row under it
    switches the season.
11. Press **Share and export** in the right panel's header,
12. then **Share link**. The link reopens the same state, reforms and place, with your changed
    assumptions. It does not keep the map layer or the open tab: pick those again.

Next: the **Why** tab for one reform's decision view and its Alternatives, the **Compare** tab
for the five side by side, **Methods & GitHub** for the sources and the
Assumption Ledger.

## The five answers

Every screen answers part of one question: **how many more homes would a rule change likely
get permitted over five years, where, why, how sure we are, and what would change that answer.**
The tool gives the answer in five parts, in the same order and with the same words everywhere
(the Why tab's Decision part, the hearing brief, the slides):

| # | Answer | Where it lives |
|---|---|---|
| 1 | **Question**: which rule, which state, what is counted, what current law already allows, the frozen-at date | the left panel (1 State, 2 Reforms, **More** for current law, the foot for the date); the **Current law card** on the Why tab |
| 2 | **Answer**: homes added, as a likely range and a middle, against the baseline | the right panel's **1 The answer**, first on every screen |
| 3 | **Where and why**: which counties gain; the funnel step that binds; the top driver | the right panel's **2 Where** and **3 Why**; a county opened on the **Answer** (where); the **Why** tab's Steps and Drivers and limits (why) |
| 4 | **How sure**: the evidence grade, the back-test, what is judgement, what would flip it | the right panel's **4 How sure**, the **grade chip** beside each headline number, and Methods |
| 5 | **Use it**: brief, table, slides, link, all from the same dated run | **Share and export** in every right panel |

- **Which run.** The left panel's line under its title names the state and the scenario; its
  foot gives "frozen at" the law and data date and the run id (the same id the exports and
  the Ask box print). Nothing sits over the top of the map. The Methods page keeps one thin
  strip with the same facts and the five answers as steps.
- **Next step.** Each part of the Answer ends with one link to the view that says more:
  **Compare all five reforms**, **Open <the top county>** (it opens at the top of the Answer),
  **See every step** (Why) and **What
  moves this number** (Why, at its drivers).
- **The grade chip.** Beside each headline number (the likely range on State and Reform, and
  the Decision view's answer) one chip reads "Evidence grade" with the engine's coverage words
  (Good, Partial, Thin, with the number of counties in each). Press it for the Methods page's
  Evidence grade part.
- **Variants, never the headline.** Alternatives, **How much reform?**, **Budget and target**
  (ADU) and an extra scenario's records sit in one closed **Variants** section under the
  answer on the Why tab. In the left panel, the bills and the extra scenarios sit in the
  closed **Variants · More scenarios** fold inside **More**.
- **Background.** Sun and shade, migration, the patterns and the rest of the state context sit
  in the closed **Background drawer**, "Background facts (not in the estimate)", at the end of
  the Answer (a county open on the Answer has its own, in its full profile): off the default
  path and off the tour.
- **One vocabulary.** likely range, middle, homes added, baseline, current law, evidence grade.
  The glossary is the one list; a word check (`node web/scripts/word-check.mjs`, also in
  `tests/test_word_check.py`) fails when an old synonym is back: today's rules, current rules,
  existing law, status quo, no-change baseline, central / median / point estimate, best guess,
  credible / confidence interval, uncertainty band, plausible range, 80% range, extra /
  additional / net new homes, confidence grade / score, evidence quality / strength.
- **On the public site,** anything that needs the live back end either is hidden or shows one
  line, the same everywhere: "Runs in the local app only (make app); not on this public site."
  Nothing says "soon".

## The layout

One menu bar sits at the top of every page, in the same place: **Home**, **Tool** and
**Methods & GitHub** (a plain page to read, with no map: the method, the data, the ledger, the
glossary, the downloads and a link to the code on GitHub). The slides open from **Share
and export** in the right panel, or from the last page of **Story**. The page you are on is the dark one. Its names
always show (on a phone in short: Home, Tool, Methods). Under
it, one map fills the screen and stays put; everything else floats over it in fixed places, so
nothing covers anything else. **Every control is on the left; every result is on the right.**

- **Left panel (controls):** the same panel on every screen, read top to bottom.
  **1 State**: the US as small squares beside a turning wheel of every covered state; the
  state in view sits on a violet band. Turn the wheel, press a row or a square to pick a
  state. With the keyboard, Up and Down turn it (the state is picked after a short pause) and
  Enter picks at once. Under it **Find a
  county** (press **/** to jump there; type a county name, or its first letters, and press
  Enter to open the first county that matches; with no match it says "No county matches").
  **2 Reforms**: the five benchmark switches, one line each: the name and the switch, with a
  small **i** that opens a short card on what the reform is (Esc closes it). The homes each
  reform adds are results, at the top of the right panel. **All five** and **Clear** sit on the title line.
  **3 Map**: what the map shows. **Colour by** is a button that opens one list: **Homes added**
  (the default), **What the law changes** (on the Why tab; see below), **Evidence coverage**,
  **Funnel stage** (Why tab, reforms that work tract by tract) and **Sunny yard** (while a
  county is open on the Answer; see [A county on the Answer](#a-county-on-the-answer)). Each row shows the colours it uses, its name and one short line on
  what it shows; the colour on has a check. One that does not apply here is greyed and cannot
  be picked, and its line says why instead (for example "open Why for one reform" or "switch a
  reform on first"). With the keyboard, Up and Down (or Home and End) move, Enter or Space
  picks, Esc closes the list, and a letter jumps to the next colour that starts with it. Two
  switches: **Over time** (the map year by year, 2000 to 2031, with a time bar at the foot of
  the map; it opens the Answer) and **Districts** (where the state has legislative districts;
  see "My district" below). Then the **Basemap** check box (streets and place names under the
  counties). One layer shows at a time. Then the view's own settings, where it has some (Why:
  the reform picker and its assumptions; a county open on the Answer: the tract picker). Then **More**, folded:
  Current law, the state's bills and the variants, Score a bill. The foot gives the frozen-at
  date, the run id and **Tour**. Which result to read is not a control: it is the row of tabs
  at the top of the right panel. **Show as** picks the unit of Homes added: *% of baseline*, *Per 1,000 homes*
  or *Number of homes*. One line says what the map shows now. A soft fade at the bottom of the
  panel means there is more below: scroll the panel.
- **Tool guide:** on your first visit to the tool, a small note under the top bar offers a
  short guide (**Start tour** or **No thanks**); it never starts by itself. With the keyboard,
  the note is the next **Tab** stop after the top menu bar, and **Esc** means No thanks (see
  [Take the tour](#take-the-tour)). The **?** at the
  end of the map buttons, or **Tour** at the foot of the left panel, plays it at any time. It lights
  up each part in turn and puts the tool back as it was when it ends.
- **Map view:** the map opens tilted; **2D** lays it flat and **3D** raises each county as its
  own shape by the homes it adds. Ctrl-drag tilts and turns the map by hand. On a wide screen the legend
  starts folded into one line (its colours between the lowest and highest class word), so the
  results get the full height; press it to open the legend, and its **–** button folds it again.
  The tool remembers your choice until you close the tab. On the tool, the top menu bar tucks into a small
  dash at the top; point at it, tap it or Tab to it to open it. **Esc** closes it again: opened
  with the pointer, it stays closed until the pointer leaves the bar and comes back; with the
  keyboard in it, Esc also moves you on to the tool itself.
- **Right panel (results):** titled **Results** on every screen. Until you pick a state, a
  reform, a tab or a county it holds one line and no numbers; a shared link opens with its
  results, and so does **Open the tool** on the introduction page (on the state's baseline).
  It shows the whole state until you pick a county on the map or in the table; the
  county's panel starts with **Back to** the state. Drag the panel's left edge (or focus it
  and use the arrow keys) to make it wider or narrower (it keeps that width for this browser
  tab), and a double-click on the edge resets it. Under its header one row of tabs picks what
  to read: **Answer** (the state's total and its counties), **Compare** (the five side by
  side), **Why** (every step, the drivers and the evidence for one reform, with a row of links
  to its parts). A county you click on the map, find with **Find a county** or pick in a list
  opens at the top of the **Answer** (the tab stays on Answer): see
  [A county on the Answer](#a-county-on-the-answer).
  The Answer reads as numbered parts:
  **1 The answer**, **2 Where**, **3 Why** and **4 How sure** (a screen shows only the parts it
  has: Compare has no "Where"). It holds the likely
  range with its middle, the change from the baseline, the top counties, the why and the
  limits, each part ending with one link to the view that says more. Under the headline range a small **unit line**
  says what it counts: the record's own label, the years (2027–2031) and "Units authorized by
  permits" (point at it, or Tab to it, for its definition). Each long line shows
  its first sentence; **More** opens the rest and **Less** closes it. Compare, Why and a
  county on the Answer end their short view with **Expand**: the full detail opens underneath, in the same panel (it
  does not get wider); scroll down to read it, and **Show less** folds it again (the second
  **Show less**, at the end of the detail, also takes you back to the button). The choice
  lasts while this tab is open. The header is one row of two buttons, the same on every
  screen: **Story** first, then the **Share and export** menu (with a county open on the
  Answer it also holds **Print / save PDF**).
- **Sticky summary:** once you scroll down the results, a thin line stays at the top of the
  right panel: the state · the scenario · the likely range · the middle. It is the same run the
  panel shows (no second request), takes no room of its own, so nothing below it moves, and
  goes away again when you scroll back up.
- The **–** button in a panel's header folds it into a small box with its title and one key
  number; press the box to open the panel again. This browser remembers it.
- **Under the left panel:** "Ask about this run", the question box (see [Ask about this run](#ask-about-this-run)).
- **Under the right panel:** the **Legend**, at the bottom right, as wide as the right panel.
  It starts folded into one line; press it to open it. It only explains: one line on what the map shows (in what unit and at what level), then the
  classes as rows (a colour, its word and its range), and, under a thin line, the special
  classes such as "Unknown". Its small **i** opens the longer words (what exactly the colours
  measure) and the basemap credit. Directly under it, one row of map buttons: zoom in, zoom out, fit (the open county or the whole state),
  **2D / 3D**, **Show range** (3D only) and **North up** (3D, once the map is turned).

**Story** shows the results as a story inside the right panel (the map stays in view): pages one at a time, with bars at the top for
how far along you are and one page count. A long page scrolls inside the panel, above the
**Back** and **Next** buttons. Click or tap the right half (or press Right or Space) for the next
page, the left half (or Left) to go back; on a phone you can swipe, and the story fills the
screen in plain, readable text. It never moves on by itself. Esc
or × brings the results back. The last page offers **Open the full slides** and **Download the
brief**. The pages are the same engine-written slides as the Slides view, so no number is new.
A new page slides in from the side you are moving towards and the bar for it fills; the first
time you see a page its big range and its charts build in, a page you have seen before shows
at once. Changing the scenario starts the story again at page 1. Under each page one small
**stamp line** says which run it is: the scenario and state · "Frozen" and the date the law
and data were read · the code, data and assumptions fingerprints · "Run" and the short run id.

**No number here.** Wherever a number is missing, the tool says why with one word and one mark,
the same in the legend, in tables, on cards and in the question box: **Nothing picked** (you
have not chosen yet), **Unknown** (no data, not measured, or withheld; hatched grey, and the
map hatches those counties too; never a zero), **Measured: none** (measured, and zero), **Not
applicable**, **Not in this build** (needs the local app or a later build) and **Working** (with
the usual wait).

**"Not measured" is not zero.** Some results are not measured in a state. Transit-oriented
density is the example: where fewer than half of a state's bus stops have measured service, no
statewide range is shown (see [Transit status](#transit-status-transit-oriented-density); which
states, if any, is printed from the saved runs in [methods/tod.md](methods/tod.md)).
Such a result never shows as 0 units and never counts as the smallest:

- in the left panel its switch still works (the left panel shows no results);
- in the right panel's bars of each reform alone it reads **Not measured**, with a hatched,
  empty bar;
- on Compare it carries a hatched **not measured** chip and its verdict in the table reads
  "not measured"; where part of it was measured, its bar row gives only that measured
  contribution, labelled so.

**Measured: none** is different: the thing was measured and the answer is zero (for example,
every bus stop was measured and none is frequent enough). A reform that was measured and adds
no homes in its likely range reads **0 (measured)** where its range would be.

**Homes permitted and after homes removed.** The headline counts homes **authorized by
building permits**: the outcome the tool measures. Two reforms can replace existing homes on
the lots they redevelop (missing middle and transit-oriented density). For those, when the run
has homes removed above zero, the expanded **Results** tab shows three bars for the reform on
one scale: **Homes permitted** (the units authorized; the same figure as the headline),
**After homes removed** (what is added to the stock of homes, net of homes removed) and
**Homes removed** (hatched, apart from the homes added). Point at a label for the record's full
name; the chart's table lists the same values. The net figure sits beside the headline, never
in its place.

**How the panels move.** Motion only helps you see what changed; it never changes a number.
Every number is the engine's own text from the first frame: nothing counts up, and a changed
number rolls only its changed digits from the old engine text to the new one. When the scenario
changes, the headline's range bar grows out from its middle mark, the evidence grade chip fades
in, the bars of each reform alone come in one after another (the ones you kept glide to their
new length), the steps from "each reform alone" to "all together" build one at a time, and the
year columns rise. On the Why tab the funnel bars build from top to bottom, the step that
binds gets a **Binding constraint** tag that glows once, and the bands of the top drivers grow
from the middle line. On Compare the bar of "how often one adds more" fills in, with a tick at 50%.
While a run loads, grey placeholder bars keep the space it will take, so nothing jumps under
your pointer. A tab change cross-fades.

**Reduced motion.** When your device asks for reduced motion (a system setting), the tool shows
every final state at once: no rolling digits, no growing bars, no slides or fades, and the
story and the slides change page with no transition. Nothing animates while the browser tab is
hidden.

One **Share and export** button sits in the right panel's header in every mode, and in the
Slides view's toolbar. It opens a menu: **Share link**, **Open slides** (not in the Slides view
itself), then the four exports below; with a county open on the Answer, **Print / save PDF**
comes last and prints the county's full profile. By keyboard: Enter, Space or Down opens it on the first
item (Up on the last), the arrow keys and Home / End move, Enter runs an item, Esc closes it and
puts you back on the button, Tab leaves it. The top of the menu names the scenario it shares.

Clicking a county centres it in the middle of the screen and opens it in the right panel (on
the Answer, at the top of the results; on Compare and Why, in their county panel, which links
to the county on the Answer). Esc closes it.

The bare address (`#/`) shows a short introduction with an "Open the tool" button; a link to a
mode (`#/state`, `#/reform/adu`, ...) opens the tool directly. The first screen holds only the
title and two buttons. Below it: the state's three headline figures (hover a label for the
engine's full wording) and how it works in three steps. The method, the data and **Every
county**, a map of the counties of the 50 states and DC from the national county model (a
check on the baseline, never part of an estimate), are on the **Methods & GitHub** page: open
**Details** on its **County model check** card. How the county model did on past years is on
that card and on the [county model method](methods/county_model.md) page. Under the map,
**County table** lists the values, and **Other views and how this was tested** opens the rest.
Four buttons there switch what the map shows: the likely permits per 1,000 residents a year
over the tool's five-year window, the growth type, how far the model missed in past years, and
a held-out place (a Census division or a named group) with how its likely ranges did when that
place was hidden from the fit. Point at or tap a county for its likely range, its last five
years, the shipped rule's figure, its type and a "thin record" tag; grey hatching means no
result (for example Connecticut's planning regions). **County table** lists the same values
for one state, sortable, and each name shows that county on the map. Until the model is
fitted, the map says it is not in this build.

<!-- generated: county_model_counts -->
2,912 of the 3,144 counties of the 50 states and DC have a result; the other 232 are left out and listed with their reason (grey on the map). Tested on earlier years, both fitted models (a Poisson model and a boosted tree model) are less accurate than the shipped rule: their typical miss was 61% and 64%, against 47% for the shipped rule, over 29,120 past five-year windows of 2,912 counties.
<!-- /generated: county_model_counts -->

On a phone the panels become one sheet at the bottom; tap "Open the controls and results" or
drag the handle up to pull it up, and drag it down (or tap "Back to the map") to lower it. The
sheet opens on the results: under a small **results preview**, one row says **Results** and
names the state and the reforms with **Change**, which opens the controls (1 State, 2 Reforms,
3 Map; **Done** folds them again); the next row holds the four tabs with **Story** and **Share
and export** at its end, and stays at the top of the sheet while it scrolls. The top of the
sheet is that **results preview** (until you pick
something it says "Pick a state below to see results"): the state
and scenario, the likely range and the middle, from the same run. Tap it to jump down to the
results. Pulled up, the sheet reaches from just under the top menu bar to the bottom of the
screen on every phone, so you can always scroll to the end of the results; the results
preview is hidden then, because the answer card at the top of the results says the same. The
legend with its map buttons, and the question box, sit just above the
sheet and step aside while it is up. The menu bar shows short names: Home, Tool, Methods.

With a keyboard, Tab moves through the screen in reading order: the menu bar (and, on a first
visit, the tour note just under it), the left panel
(the state list, the search, the reforms, 3 Map, the view's settings, More), the map, the
right panel (its buttons, then its tabs, then the results), the legend, the map buttons and the question box; Shift+Tab
goes back the same way. Every control shows the same violet focus ring. After a
view change the pressed tab keeps the focus, and nothing that moves ever takes the focus.
On the map, Left and Right step through the counties from the most homes added down, and
Enter opens the one named (on the Answer, with the keyboard on its name; Esc closes it and
puts the keyboard back where it was). The result tabs (Answer, Compare, Why) are one Tab stop:
Left and Right (round the ends), Home and End move along them without opening anything, and
Enter or Space opens the one you are on. In another row of tabs, Left, Right, Home and End
move between them. In
the state list, Up and Down move the band and Enter picks. In the Story, Right or Space goes on, Left
goes back and Esc closes. Every chart has a **Table** twin with the same values.

## Ask about this run

The question box in the bottom-left corner answers a plain question from the run on screen.
It has two forms. The **fixed-rule box**, described first, works everywhere, including the
no-server site, and uses no AI. The **Ask assistant**, described after it, is an optional AI
chat: the live app shows it when its server holds a model key, and the public site shows it
when whoever runs the site has switched it on (with limits, and the fixed-rule box as the
fallback; see [On the public site](#on-the-public-site)). The badge on the box says which form
you have: "Fixed answers" or "AI".
Press "Ask" to open it, type a question and press Enter (Shift+Enter starts a new line), or
press one of the suggested questions for the state. Your question shows on the right; under it,
"Looked up N records" opens the list of the records this answer read (this run, the back-test,
the ledger and so on), then the answer. While it reads, the round button turns into a stop
square. In this box no AI model is involved: the answer is a fixed template filled from those records.
It can answer:

- **How many homes?** The likely range a reform (or all five) adds, its middle estimate and the
  baseline it is compared with.
- **Why does the baseline look high (or low)?** The baseline's range, its rule, the past years it
  reads and how often ranges like it caught the real total. When a separate check is on record
  (for Pennsylvania, the 2022–2025 window), it names it with its id.
- **What drives the result?** The top three inputs, each moved alone from low to high.
- **Is it law?** The rule records for the reform: citation, status, start date, the date it was
  checked and its scope. No record means "unknown", never "no rule".
- **What is missing?** For a result with no measured number (for example transit-oriented density
  in Wyoming), the box says so, quotes the reason and names the next missing observation. It
  never puts a number there.
- **Will it reach a target?** Only the targets that were worked out in advance (the policy dials'
  target rows). Any other target is out of range for this run, and the answer says so.
- **Will ADUs reach a target within a budget?** ("Will ADUs reach 5,000 homes with a $20 million
  budget?") The answer reads the budget-and-target grid's tested cells: for the target, the
  options on the trade-off between cost and the share of draws meeting it, each with its share,
  standard error, net cost and range. A target between two tested ones gets both tested cells;
  one outside them is out of range. Without the grid in the build, it says so.
- **Can I build at this address?** The tool works at state, county and tract level and makes no
  lot-level decision; with a county picked it lists the local rules on record and their official
  links.
- **Can I share this number?** The exact link that reopens the view, the run id and the table
  download.

Each answer has a status ("From this run", "Not known from this run", "Out of range", "Not in this
run", "Can't answer"), the run id and period, a link that reopens the same scenario, and "Show the
record", which opens every record the answer cites with its formula and sources. A scenario with
changed assumptions on the static site says it is not in this run; it never falls back to the
default run's number.

No AI model is involved: the box matches words to a fixed list of question types and fills a
written template with the run's own text. Your question is answered inside the page. It is not
sent to the server or anywhere else, and it is not kept.

### The Ask assistant (live app, optional)

When the live app's server was started with an Anthropic key (`ANTHROPIC_API_KEY`), the box
becomes a chat with an AI assistant, and its badge reads "AI" instead of "Fixed answers". Without the key,
you see the fixed-rule box above, unchanged. The public site can have the same assistant (see
[On the public site](#on-the-public-site) below).

- **Ask in your own words.** Type a question and press Enter (Shift+Enter starts a new line), or
  pick a suggested question. The answer is short, in plain words, and ends with the run id or
  the source it used.
- **Where the numbers come from.** An Anthropic Claude model writes the words, but it can only
  read the tool's own results through fixed lookups (the same data the screens show). Every
  number and source in an answer comes from one of those lookups in this chat. If a lookup has
  no answer, it says "Not in this tool's data." and does not guess.
- **Check it.** Chips under the answer open the screens and sources it used. "How it was
  answered" lists each lookup in plain words, the run id and the model. "Explain more" asks for
  the details.
- **Stop, clear, switch.** Stop gives your question back. Clear empties the chat. "Fixed-rule
  answers" switches to the fixed-rule box at any time ("Use the AI assistant" switches back; the
  chat is kept).
- **What it will not do.** It gives likely ranges, never a single number alone, and never says
  "forecast". It says when a bill is not law, treats the county model as a check and the fitted
  take-up row as an upper reference, gives no legal advice and no advice about one address or
  lot, and stays on housing, places, data and this tool.
- **Limits.** A cap on questions from one address within a few minutes, and a daily total
  for the server. Over
  a limit it says how long to wait; the fixed-rule box still works. The limits are listed on the
  [method page](methods/ask_assistant.md#limits).
- **Privacy.** Your question, the earlier turns of the chat, what is on screen (state, reforms,
  setting, screen, county) and the lookup results go from the server to the model provider,
  Anthropic. The tool keeps nothing: no account, no log of questions or answers, and the chat is
  gone when you reload the page. Do not type personal details. The panel says this in one line
  before your first question: "This tool keeps nothing. Your question, the screen you are on and the tool results go to an AI service (Anthropic). Not legal advice."

How it was built and tested, and its score on the test questions:
[the Ask assistant method page](methods/ask_assistant.md).

#### On the public site

The public (no-server) site can show the same chat. A small function on the site's own address
runs the same assistant, with the same rules, over the run files the site serves. So:

- **It is an AI.** The badge reads "AI" and every answer says "AI answer". A model writes the
  words; every number and run id comes from the site's own saved runs, and the answer names the
  record it used. Check it before you rely on it.
- **It is limited.** Questions are at most 500 characters. Each visitor gets 10 questions in 10
  minutes, answers are short, and there is a daily total. These counters are kept by each running
  copy of the function, so they are approximate for the site as a whole.
- **It can be off.** When it is switched off, has reached a limit, or fails, the box shows the
  fixed-rule answers instead, with one line saying so, and answers your question that way.
- **Only saved runs.** It reads what the site holds: the default runs of each reform, the package
  and the baseline. Changed assumptions or a mix of reforms need the local app, and it says so.
- **Turning it off** (for whoever runs the site): set `ASK_LIVE=off` in the host's environment,
  or build with `hosted_ask: "off"` (or `assistant: "off"`) in `assumptions/static_site.yaml`.
  Details: [the hosted site](modules/ask.md#the-hosted-site-apiask).

### Score a bill (live app, optional)

On the State screen, the left panel's **Score a bill** section takes a real bill and runs it
in the engine. It is in the live app only; the no-server site says "Live app only".

1. **The bill text.** Pick an example bill, type the address of a bill page on an official
   legislature site (Pennsylvania, North Carolina and Washington pages are read by the server),
   or paste the text. For Oregon and Maine, open the official page from the link and paste the
   text.
2. **Propose levers.** An AI model (Anthropic) reads the text and proposes which of the
   engine's levers its provisions match, each with a passage from the bill. A script checks
   every passage word for word. Passages it cannot find are listed under **Not checked** and
   cannot run. This step needs the server's AI key; without it the section says the AI part
   is off.
3. **Confirm.** Each checked lever shows the bill's own words, what the engine will run, the
   number read from the passage (only when it is written there), and the AI's short note.
   Untick any lever the bill does not really do.
4. **Run the confirmed levers.** The State screen opens on that scenario. The results, map
   and county table are the engine's, as for any scenario, and a card at the top lists the
   levers and their passages. If two levers reach the same lots, the panel names them; untick
   one.

The AI never makes a number. The tool keeps nothing you paste. Not legal advice. The method
and what it cannot tell you: [the Score a bill method page](methods/bill_score.md).

### AI draft of the brief and story (live app, optional)

The card appears only when the server has an AI key; without one it is not shown at all.
Below the results on the State screen, the folded **AI draft** card writes a short draft of the
hearing brief and a short story for the scenario on screen. Press **Write an AI draft**. The
server runs the scenario through the engine, an AI model writes the draft from the fixed-rule
brief's facts, and a script checks every number in it against the engine's own text. A sentence
with a number the engine did not write is removed and listed, with that number, under
**Removed by the number check**. The fixed-rule brief stays the reference: its link is in the
card. The check does not prove a number sits in the right sentence, so read the draft against
the brief. [Method](methods/ai_brief.md).

## Take the tour

A short guided tour walks a first-time reader through the screen, one part at a time:
**Controls** (the left panel), **1 State**, **2 Reforms**, **3 Map**, **The map** (point at a
county for its circle), **Results** (the right panel and its tabs: Answer, Compare, Why; a
county you click opens at the top of the Answer), **Make it wider** (the panel's drag edge; wide screens only) and **Story and share**.
The Background drawer is not on it. Each step darkens the screen except for the part it
explains and puts a small card beside it, never on top of it.

- **Start it** with **Tour** in the left panel's foot, the **?** at the end of the map
  buttons, or on the introduction page. If no reform is on, the tour switches on accessory
  dwelling units first, so the results have something to show. When it ends, the tool goes
  back exactly as it was.
- **First visit:** the tool offers the tour, it does not start it. A small note just under
  the top bar asks "New here? Take a 1-minute tour", with **Start tour**, **No thanks** and a
  close button. Answering the note, or finishing or skipping the tour, stops the note coming
  back in this browser.
- **The note by keyboard:** it never takes the keyboard from you. Press **Tab** right after the
  top menu bar to reach it. **Esc** means No thanks, inside the note or anywhere Esc has
  nothing else to close; the keyboard then goes back to where it was before you reached the
  note. A screen reader announces the note when it comes in.
- **Keys:** Enter or Right goes to the next step, Left goes back, Esc closes. Tab stays inside
  the card. When the tour closes, the keyboard is back where it was.
- **On a phone** the tour lowers or raises the panel sheet for each step, and leaves out the
  drag-edge step. A card whose part is not on the screen shows in the middle instead.
- With reduced motion turned on, nothing slides or fades.

## My district

For "what does this reform mean where my voters live?".

1. In the left panel's **Map** section, pick **Districts**. The legend shows **House** and **Senate**:
   pick the chamber.
2. Each district is shaded by the homes the switched-on reforms add there per 1,000 of its 2020
   homes (middle estimate). Grey means no reform is on. **Hatching** marks a district where more
   than a set share of its homes (the ledger value `districts.split_caveat_share`; the legend
   shows it) are in census tracts it shares with another
   district: inside those tracts the added homes are shared out by where homes stood in 2020, so
   read its numbers with more care. In 3D each district stands as one column (the middle
   estimate, with a glass cap up to the likely high value).
3. Point at a district for its likely range. Click it to open its brief in the right panel.
4. Or use **Find my district** (press **/**): type the district number, its name, or your
   county. A county lists every district that holds some of its homes. Up and Down move through
   the list; Enter opens the district.
5. The brief shows the added homes for the scenario, the baseline, each reform's range, each
   reform's top driver (statewide; with several reforms on, press "Show each reform's top
   driver"), what the numbers cannot tell you (the first three as short lines; **Show all
   limits** opens every one), the counties the district covers and which plans
   were used. **Print / PDF** prints it on one page. Esc or **Close** goes back.

District numbers are shares of the tract and county results, not separate estimates. The fee
cut, parking and the baseline are worked out by county, so a district gets them in proportion to
its homes in each county. The static website includes the district view for every exported state.

## The modes

Every number on every screen comes from the engine. Click (or press Enter on) any underlined
number to see where it comes from.

### 1. State

The home screen.

- **Left panel (Controls):** the same panel as on every screen (see [The layout](#the-layout)):
  pick a state under **1 State** and turn reforms on and off under **2 Reforms**. **All five**
  switches on the five benchmark reforms together; **Clear** turns everything off. A state
  whose range was not checked in the hold-out study carries a "thin data" tag, and the Methods &
  GitHub page says what it lacks. The static website holds one reform at a time or all five: a
  switch whose press would make another mix is greyed, and pointing at it says why (that mix
  needs the local app). In Pennsylvania two bills (HB 2186 and SB 1346) are offered too, under
  **More**. Each bill reaches the same lots as the ADU reform, so switching one on switches the
  ADU reform off.
- **Legend (under the right panel):** its first line says what the map shows ("Homes added · %
  of baseline · by county"). With a reform on, it shows the classes as rows; press one to fade the
  other classes on the map (press it again to show all). The County table button is in the right
  panel's header.
  What the map shades is picked in the left panel's **Map** section: *Homes added* in *% of baseline*
  (the default; when nearly every county falls in one of its classes, so the map would be one
  colour, the map opens on *Per 1,000 homes* instead and the key says so), *Per 1,000 homes*
  (homes added per 1,000 existing homes) or *Number of homes*; or *Evidence coverage* (how
  much evidence stands behind each county: local data, verified local rules read, and a
  baseline back-test that was not far off; *Good* is two or three of these, *Partial* one,
  *Thin* none). The classes and their breaks come from the server and never move with the
  scenario. The County table shows the same values, including each county's coverage checks.
- **Map:** each county is shaded by the homes the reforms add there as a share of its own
  baseline (middle estimate): *Little effect*, *Adds some* or *Adds a lot*. The breaks are the
  verdict thresholds of the Assumption Ledger (the legend shows them), so the colours mean the
  same thing whatever is switched on. Grey means no data. When a reform is switched on, the
  counties that change fill in from west to east. Point at a county to see a card with its
  likely range; click it to centre it and open its panel (the rest of the state dims; Esc or
  "Close panel" goes back).
- **Keys on the map:** click the map (or Tab to it), then Left / Right step through the counties
  from most homes added to least, with the card on each; Enter opens the one shown; Esc lets go.
  Shift with the arrows turns and tilts the map in 3D.
- **A county with no baseline:** where the baseline for a county is 0, a share of it means
  nothing, so the county is put in its own class, *No baseline*, and the table and card say
  "No baseline to compare; adds N homes" instead of a percent.
- **3D view:** press **3D** on the map's right edge. The map tilts and a column stands on each county; its
  height is the homes added there (with no reform on, the baseline). The solid part reaches the
  middle estimate (P50) and a pale glass cap reaches the likely high value (P90); point at a
  column to see a thin dark mark at the likely low value (P10) and a card with the likely
  range. **Show range** hides the caps. Zoom in past the county columns and one column stands on
  each census tract instead (the reforms that work tract by tract; fees and parking work by
  county, so the tract columns leave them out). The column sizes are fitted to the screen and
  keep their size as you zoom; the legend shows three columns at the same scale, with ticks at
  the tallest one's middle and high values. Colours are the same classes as the flat map. The
  first time, the columns rise from north to south; a new scenario grows or sinks them from
  west to east. Drag with the right mouse button (or two fingers) to turn and tilt; the tilt
  follows the zoom until you tilt by hand. Press **2D** to lay the map flat again. With reduced
  motion asked for, every change is instant.
- **Projection** (when and where the homes added would show up, under each model, and how sure
  we are): in the **Map** section, pick **Projection**. It is the map's one time view and replaces
  the old "Permits by year" layer.
  - **Show** (left panel): **Today's pace** (the baseline), **With a reform** (pick the reform),
    **Added by a reform** (only the homes the reform adds) or **Model A vs Model B** (pick two).
    The four sit together as one choice; the one on is shaded and holds its picker. A picker
    opens a list like **Colour by**: each reform with the colours it gives the map, its name and
    one short line on what it is; the one on has a check. In **Model A vs Model B**, a reform
    that cannot be picked is greyed with the reason (Model B cannot be the same as Model A).
  - **Count:** **This year** or **Since 2027** (added up). Today's pace opens on "this year"; a
    reform opens on "since 2027", because a reform ramps up.
  - **Units:** per 1,000 homes, homes, or % of baseline (only for homes added by a reform). Each
    has fixed classes, the same in every year (per 1,000 homes uses the history's classes), so a
    colour change from one year to the next is real, not a rescale.
  - **Time bar** (under the map): 2000-2025 are the homes permitted each year (history); 2026 is
    hatched, carried at today's pace and not counted; 2027-2031 carry the likely range. Above the
    bar, the state line shows the history, then the baseline's band, then the reform's middle.
    Diamonds mark the dates laws come into force; when the slider passes one, a chip says what
    came in. Drag the slider, use the arrow keys (Home and End jump to the ends), the step
    buttons, or **Play** (any key stops it). With reduced motion asked for there is no Play and no
    animation: use the steps.
  - **Year card** (top of the right panel): the year, the model, the homes so far with the likely
    range, the top counties with their rank (ranked by the unit you picked; when that is per
    1,000 homes the heading says "ranked per 1,000 homes", the same unit as the map's **Per
    1,000 homes**, and the figure beside each county is its homes), one line saying the
    baseline keeps today's pace, and
    the county back-test sentence (how often county ranges caught the real result; so the ranges
    do not promise eight in ten). A state without a county back-test has no such line.
    Counties with Thin evidence are hatched on the map and named in the card.
  - **Model A vs Model B:** the counties are coloured from "B adds more" to "A adds more" (fixed
    shares of paired draws). The card
    gives the state's share of paired draws where A adds more and, for an open county, "A adds more
    here in X% of paired draws" with the range of the difference (2027-2031 total). When the
    export has no paired draws, it shows the difference of middles and says a range needs the
    paired export.
  - Pointing at a county shows the year's middle and its likely range (P10 to P90). Zoomed in, the
    legend says that tracts show five-year totals only (tract by year is not saved). The 3D view is
    off while Projection is on. Every number is the exporter's (`ST/projection/`); the page only
    picks and formats them.
- **County table:** the map's values as a table you can sort, for keyboard and screen-reader
  use. It opens in the right panel. Press a county name to open its panel.
- **County panel:** the county's baseline, the homes added and the change, each reform alone in
  the county, and a small map of its census tracts shaded by the homes one reform adds in each
  tract, with the same values in a table. "Past accuracy" says how this tool's baseline did for
  the county in past years (how far off, and how often its range caught the real total). Where
  the county's zoning rules have been read and checked for most residents, "Local rules read"
  says the ADU estimate uses them instead of the statewide guess, and lists the rules.
  **On the map, stage by stage:** the map opens on **Homes added**, the homes this reform alone
  adds. For a reform that works tract by tract, the next tabs step through its
  funnel (lots in scope → physically fit → financially feasible → expected permits; for
  transit-oriented density the first three are acres of land). The map shades every county,
  and the open county's tracts, by that stage; the panel shows the county's and the state's
  likely range for it. Left / Right move between stages and **Play** steps through them (any key
  or click stops it). Shading compares stages of the same unit only; when the unit changes the
  key says "Scale changes: now homes, not lots." Point at a tract for a small bar per stage. For
  fees and parking, which work by county, the panel says so instead and the legend shows the
  same classes as the State screen.
- **Right panel (Results), Answer tab:** one column with everything in view (no **Expand**
  here), in the numbered parts. With no reform on: **1 The answer** gives the baseline's middle
  and likely range, three facts and the permits by year beside the years ahead; **2 Where** the
  top counties by baseline homes and **All counties (table)**; then the state's basics (homes,
  costs, people; background only). With reforms on: **1 The answer** leads with the homes added
  (likely range and middle, a range bar and the grade chip), three facts (the change from the
  baseline, the baseline, the years); with two or more on, each reform alone as bars and how
  they add up; homes permitted and after homes removed where a reform removes any; and the homes
  added each year as columns. **2 Where** lists the top counties by homes added, with **All
  counties (table)**. **3 Why** shows one reform's funnel (lots to homes) and the verdict.
  **4 How sure** gives the engine's line on how often the likely range holds across the simulated futures, the first limit, the evidence strip and
  a link to what has been checked. The folded **What the baseline is built from** card (with
  its tags: a nowcast warning, the reconciliation) sits in 1 The answer (nothing on) or 4 How
  sure (reforms on); the full card is on the Methods & GitHub page. The last line opens the
  two-page hearing brief. The drivers, assumptions and full limits are on the **Why** tab.

### 2. Reform

One reform at a time, run alone. The map shades the counties by what this reform alone adds.
The left panel holds the controls: the reform picker, "Add to scenario", the funnel stage
switch for the map and the **Assumptions** (each with Range / Low / Central / High / Custom).
This is the **Why** tab of the right panel. It opens short, in one column, with one row of jump
links on top: **Decision** · **Drivers and limits** · **Steps** · **Evidence** · **Full detail**
(press one to scroll to it; there is no second row of tabs). The short view holds
**Decision**: the homes added as a likely range (said once here; its middle is an underlined
number), the decision in a few bullets (the verdict and why, a state law already in force, the
county that gains most, what to ask next), the biggest loss and **All counties (table)**; and
**Drivers and limits**: the top drivers and what the model cannot tell you (its first three
limits as short lines; **Show all limits** opens every one in full). **Expand** at its
end (as on Compare and a county on the Answer) shows the rest in place, and a jump link to one of these parts
opens it: **Steps** goes from eligible sites to homes built, with the binding constraint;
**Evidence** lists places where a similar rule was tried; **Full detail** gives the numbers with
their sources (each number opens its formula, sources and assumptions), the decision view (its
step 5 "Use it" also holds the brief preview), how sure, the **Current law card** (what this law
changes, the transit status, implementation, and the state's bills shown as "did not pass
(session ended 30 Nov 2026)" what-ifs), the closed **Variants** section, "never the headline":
Alternatives, How much reform?, Budget and target, and what would narrow the range.
**Show less** puts the short view back.

- **Decision view** (in Full detail): the briefing in five steps, one line and one small chart
  each. *Question*: the reform, what is counted (homes added, as units authorized by building permits),
  the years 2027-2031 and the date the model is frozen at; "The reform as modelled" opens its
  definition. *Answer*: the homes added (likely range), how often that happens across the
  simulated futures, and the years one by one when the engine splits them. *Where and why*: the
  county that gains most, the binding constraint, the top driver, and how many counties have
  good, partial or thin evidence; Drivers and Limits are one press away. *What to change*: the
  question to ask next, and one variation: the input that matters most moved to its high value,
  on the same simulated futures (on the static website this needs the local app). *Use it*: the
  Full brief, the table and the share link.
- **How sure:** the share of the modeled draws in which the reform adds at least each of a few
  set numbers of homes (the thresholds are Assumption Ledger entries), as a step chart, each with
  its Monte Carlo standard error (draw-to-draw noise only); the homes added as a share of the baseline in the same simulated future; and what it
  costs. For the fee cut: the fee revenue given up, the public cost per added home, and the cost
  per added home if the cut were limited to one group of counties. For parking: the builders'
  saving. Other reforms have no direct public cost, and the page says so.
- **Binding constraint:** the funnel stage that loses the largest share of the step before it
  (worked out in each simulation draw; the card gives the middle draw and the likely range),
  with who acts there (state, municipality, utility, builder or household) and the next question
  to ask. Fees and parking have no site funnel; the card names the one lever they work through.
- **What would narrow the range** (under the drivers): how much of the uncertainty each input
  causes, and the research-agenda sentence (which input, if known, would shrink the range most).
- **About this chart:** the (i) under a chart opens its source and the longer method words.

- **What it adds:** the homes added and the change from the baseline, with the verdict.
- **Alternatives** (in the Variants section, benchmark reforms only): one headline per reform,
  and behind this one click a compact table of every named alternative the tool has built for
  it, for example verified local parking minimums, the older Massachusetts 3A acre-share rule,
  budget-capped ADU programs, the practical-capacity screen, project choice on shared lots and
  the Census-comparable scope. Each row gives the homes added (middle and likely range), the
  change from the headline worked out on the same simulated futures (the alternative minus the
  headline in each future, then its middle and range), how often it is below or above the
  headline, one line on why it exists, and whether it is built. An alternative that is not built
  says why. The first opening after a change can take a few minutes on a large state; the static
  website shows it only when it was exported. Each row carries a tag: **upper reference, fitted to
  California** (for now one ADU row, take-up as California's permits show it) or **team
  judgement** (every other row). A fitted row is never the headline and is never named the
  widest swing.
- **The funnel:** eligible lots, then lots with room, then lots where building pays, then homes
  permitted in five years. Each step shows a likely range and its formula. Pointing at a step
  shades the map by that stage, county by county (the other steps dim); the later homes steps
  all show the last map stage, expected permits. Under the card, **On the map** steps through
  the stages with tabs and Play, as in the county panel (with a county open, its tracts too).
  Fees and parking work through cost, not lots, so they have no map funnel; a sentence says so.
  Lots and homes keep their own scales: the first bar of each unit says so ("Scale: lots", then
  "Scale changes: now homes, not lots."). The step the engine names as binding carries the tag
  **Binding constraint:** and the step's name; the step the headline counts carries the tag
  **Headline**.
- **Top drivers:** the sensitivity tornado. Each input is moved alone from its low to its high
  value; the bar spans the homes added at each end, around a centre line at the result with
  every input at its central value. On a large state this takes a few minutes the
  first time, so it loads after the rest of the page.
- **What the model cannot tell you:** the limits of this reform and of the whole model. The
  first three show as short lines, with how many more there are; **Show all limits (N)** opens
  every limit in full, in place, and **Show fewer** folds them again. A printout has them all.
- **Assumptions:** every Assumption Ledger entry the reform uses, with its low, central and high
  value. By default the model draws each across its range ("Range"). Pick Low, Central or High
  to pin it, or type your own value and press "Set custom". Changed rows are marked "Yours";
  "Reset all" undoes them. Your choices go into the share link and apply on every screen.
  On the static website this needs the local app, and the page says so.
- **Evidence:** places where a similar rule was tried, with what was permitted before and after
  and how far it carries over.
- **How much reform?** (Decision part, in Variants, folded, benchmark reforms only): the policy dial (see
  [How much reform?](#how-much-reform)).

**What the law changes.** In the left panel's **Map** section on the Reform screen (the benchmarks and the two
Pennsylvania ADU bills), it shades each county by how much of it has an answer (a rule read there,
or a state law in force, such as the Massachusetts and Vermont ADU laws), and gives one of four
answers: **already allowed** (the rule
in force already gives what the reform gives, so it adds nothing there), **allowed, condition
changed** (allowed today, but behind a hearing, an owner or size rule, a parking minimum or a fee
the reform removes or cuts), **newly allowed** (the rule in force does not allow it), and
**unresolved** (nobody has read a rule in force that answers the question; the model uses its
statewide range there). Places a bill does not reach, such as Philadelphia and Pittsburgh under
a planning-code bill, are "outside this bill" and are left out of the shares. The legend gives
each answer's share of the state (in single-family lots for ADUs and missing middle, residents
for parking and fees, homes near a major stop for transit density) and the share of the added
homes that sits in unresolved places. Switch between **Units authorized** (the engine's added
homes) and **Legal capacity** (how many homes the law change makes legal: a range, from the
places read up to every unresolved lot). Click a county for its card: the bill's section and
effective date, the denominator, whether the number is observed or a fallback, the model step
each answer changes, and every municipal rule read there with its section and dates. "County
table" in the legend lists the same values for every county. **Read next** lists the unread
ordinances that matter most, with how much the statewide number would move if each were read as
permissive or restrictive, whether that would change which option adds more homes, and the
review effort. The static website shows this only when it was exported; otherwise it says it
needs the local app.

**This rule changed here.** If you know a rule has changed, press **This rule changed here** on
the county card (or on a municipality's row). Give the section, its effective date, what the
rule says now and a short quote. The tool does not change the estimate. It shows a what-if: how
the statewide number would move with that reading, worked out draw by draw on the same draws as
the benchmark, and why it may not move (the rule is not in force yet, or the county's readings
stay under the 50% bar). It also gives you a draft row to save, marked "proposed — not
verified", to send for review. The correction counts only after someone checks the text and
marks the row verified. This needs the local app.

### Transit status (transit-oriented density)

Transit-oriented density adds homes only near major transit stops, and whether a stop is major is
known only where an agency's schedule could be found, read and counted. The **Transit status**
card on the Reform screen answers five questions for the state, and for every county under
"Every county": was a schedule feed **discovered**, is its **use allowed**, was the **service
measured** (how many bus stops had their departures counted), is there a **frequent stop**
(and one frequent at peak), and is the mid-rise building **feasible** there. Each answer has a
word and a mark. **Unknown (not measured)** is dashed and hatched; **Measured: none** (every stop
was measured and none qualifies) is a solid outline. They never mean the same thing: unknown is
not zero. "What the answers mean" lists every answer. A county card (pick a county) shows the
same ladder for that county.

When fewer than half of a state's bus stops have measured service, the tool does
not show a statewide range for transit-oriented density anywhere: the headline, the decision view,
Compare, the slides, the hearing brief and the question box say **Not measured** (statewide),
give the completeness label ("Partial footprint: … bus stops … have measured service") and the
**measured contribution** (the middle of the homes near stops that were measured). The lever,
plausibility and dial cards and the drivers are left out for that reform, with the rule in their
place. A package total keeps its range, with a note that it counts transit-oriented density by
its measured contribution only. When the footprint is partial but above the rule, the range is shown with its
partial-footprint label beside it. A range that is zero from its low to its high value is a
measured zero: screens, slides and tables print it **0 (measured)**, never as "not measured". The states with a measured
zero or no statewide range are listed from the saved runs in [methods/tod.md](methods/tod.md).

### Extra scenarios

Five more reforms answer questions the five benchmarks leave open: transit zoning with funded
infrastructure, housing by right on commercial land, adaptive reuse (office and retail
conversions), starter-home lots, and fee deferral or waiver with affordability terms. The method
note is [methods/extra_scenarios.md](methods/extra_scenarios.md).

- **Where:** in the left panel, under **More**, the folded **Variants · More scenarios**
  group (with Pennsylvania's bills); on the Why tab, also the folded **Extra scenarios** group
  under the reform picker in the left panel. The group opens by itself when an extra is on. The list, the titles and the
  descriptions come from the engine (`GET /api/v1/reforms`, `kind: "extra"`, and
  `GET /api/v1/scenarios`).
- **Never a default.** "All five reforms", the Compare mode, the package and the tour use the five
  benchmarks only.
- **One that overlaps is greyed out.** Some extras reach the same lots or projects as a benchmark
  (funded transit zoning and the transit reform, commercial land and both transit reforms,
  starter-home lots and the ADU and missing-middle reforms, fee deferral and the fee cut). The
  engine will not count those homes twice, so it refuses the pair. With one of them on, the other
  switch (and its "Add to scenario" button) is greyed out and says why: "Not with ...: they reach
  the same lots or projects." Switch the first one off to use the other.
- **Reform mode:** an extra shows its range, funnel, drivers, limits, assumptions and brief like a
  benchmark, plus "Everything this scenario reports": each of its records with its likely range
  and formula. The lever, plausibility, policy-dial and implementation cards stay benchmark only.
- **Adaptive reuse** adds no permits: a conversion changes an existing building, which the
  Building Permits Survey does not count. Its homes show apart, under **Outside the permit
  count**, with the engine's own record name and range, and never join a package total.
- **Static website:** an extra whose run was not exported shows "Needs the local app (make app)."
  under its switch, and its Reform page says "This scenario needs the local app (make app)."

### 3. Compare

The map shades the counties by all five reforms together. Left panel: the state and the reform
switches (the reforms that are on are marked in the bars). Right panel: each reform run alone,
as likely-range bars on one scale (the mark is the middle estimate), then all five together;
**Expand** adds the rest. The right panel uses the numbered parts **1 The answer**, **3 Why**
and **4 How sure**. A reform that is not measured statewide carries a hatched "not measured"
chip and is never ranked as a zero: where part of it was measured, its row gives only that
measured contribution, labelled so; otherwise it is listed after the measured reforms, with no
bar. For the two reforms that add most ("Top two"), a split bar shows how often the first adds
more across the paired draws, with one plain line beside it. **Where each one adds homes**
shows one tiny map per measured reform, each from that reform run alone, all on one scale (the
homes added as a share of each county's baseline, as on the map), with the scale's words under
them; a screen reader hears each map as one picture with the number of counties in each colour.

**While it runs.** All five reforms on a large state can take a few minutes; the panel says
"Running all five reforms…". If the run passes the server's time limit, the tool asks again by
itself and the line says which try it is on: "Still running — retrying (n of 6)". If the run
fails, the panel says so, with the reason, and **Retry the comparison** asks again. A state
bill's row (each bill is its own run) keeps its place while it runs; if its run fails, the row
says **Did not run** with its own **Retry**. A tiny map that fails to load says **Did not load**
with its own **Retry**; it is never left blank without a word.

Expanded, everything shows in place, one level (no fold to open inside it; **Show less** at the
end closes it): the card "How the five add up" shows each reform alone added up, minus lots
counted twice, plus savings that feed another reform, equals all five together; then the
engine's own sentence for the top two (with the other ADU
counts and the inputs that would flip their order, one per line), the table ("Download CSV"
saves every state and county record of that run), **More comparisons** (how the reforms add up
and whether their order holds, see [Comparisons](#comparisons)) and **Budget and target
(ADUs)** (tested ADU options against a target and a budget, see
[Budget and target](#budget-and-target)).

### Budget and target

A housing committee asks: "with this budget, which option has the best chance of reaching our
target, and at what net cost?" Open **Budget and target (ADUs)** on the Compare screen, or press
**Budget and target** in the ADU reform's Decision part.

- **Inputs.** A target (additional ADU authorizations, 2027–2031), a budget ceiling in dollars
  (blank for none), the accepted chance (the smallest share of modeled draws you accept), the
  award size, and which options are allowed: the law change only, a state program only (today's
  law), or both.
- **What you get.** For every tested option: the five-year added homes (likely range), the share
  of modeled draws that meet the target with its Monte Carlo standard error, the net public cost,
  the upfront appropriation, the award, the authorizations taken from later years, the owners
  funded, the key lever (the law change or the program money), whether it is on the Pareto set
  (no other tested option is cheaper with an equal or higher share), and its status: meets the
  target at your accepted share, below it, or over budget. A chart plots cost against the share
  meeting the target, with the Pareto set joined; its **Table** button lists the same points.
- **Flags.** Each has its own mark and words: *input missing* (no target), *outside the tested
  range*, *between tested values*, *budget exceeded* and *no tested option meets both*.
- **Nothing is interpolated.** The grid holds only tested appropriations, awards and targets
  (`assumptions/adu_budget_grid.yaml`; they are illustrative settings, not estimates). A target
  between two tested ones is shown as a bracket: the cells of both tested targets, never a value
  made up between them.
- **Covered share.** The law reading behind the law change: the statewide shares of
  single-family lots already allowed, changed, newly allowed and unresolved, and the share of
  added homes in unresolved places (the same reading for every cell).
- **How to demo it** (folded; it runs the ADU variants, so the first time takes a few minutes):
  the ADU benchmark range with its outcome scope and date; predictable approvals; financed access
  on the same draws (the old variant with **no appropriation limit**, labelled as such); a
  budget-capped program; and whether the ranking of the two levers holds once the budget is
  capped.

On the website the panel needs the grid file; without it, it says it needs the local app.

### A county on the Answer

One county (or census tract) under your scenario. There is no Place tab: click a county on the
map, find it with **Find a county** at the top of the left panel, pick it in the top counties
or the county table, or step to it on the map with Left and Right and press Enter. The Results
stay on the **Answer**, and the county heads it; the state's results follow under it. The
county is in the address (`c=`), so a reload or a shared link opens it again, and the
**Answer** tab, pressed on Compare or Why, opens the county you last opened in this state. An
old link to the Place screen (`#/place/<county>`) opens the Answer with that county.

The short view: **Back to <state>** and a close button (Esc does the same, and puts the
keyboard back where it was), the county's name, then its result: the middle in large type,
its likely range (press it for the formula, inputs and sources), its rank among the state's
counties and a tiny map of where it is. Under it its other numbers (the baseline, the change
from it, each reform alone), the State House and Senate districts that cover it, whether the
rule is in force there (one benchmark reform on), up to six key figures (people, homes,
permits, cost, transit, places like this one; press one to go to that section) and
**Background facts (not in the estimate)**. The left panel holds its one control, under
"County: <name>": pick one census tract. While the district layer is on, the county search
finds districts instead.

**Expand** adds the homes added in each census tract (a map and a table, with the funnel's
stages), the county's notes, how the county ranks among the state's counties, then each
section with a chart led by its headline, a few points and up to three charts (each with a
"Table" button that shows the same values). Everything else sits in one closed **More
detail** fold: every section's facts (each names its source and year) and its other charts,
whether each rule is in force here, the card "How sure: two separate signals" (see
[Explanation cards](#explanation-cards)), the source list and the Background drawer.
**Print / save PDF**, the last item of the **Share and export** menu, opens the full detail and
**More detail** and prints the county alone (or saves it as a PDF). A section with no data for
the place is not shown as an empty box: it is listed under **Not measured here**, with which source the section is built from
and what that source covers (for example "published for every state, by county", or "local
only: only for counties 42101"). Not measured never means zero.

**Background drawer: "Background facts (not in the estimate)".** At the end of **More detail**
(expanded), a closed drawer holds facts about the state and its counties: sun and shade (a
pilot for backyard homes), migration, jobs at large employers, investor-financed home
purchases, a county screen and the pre-declared patterns. Each value carries the badge
"Context — not used in the estimate": none of it feeds the estimate, and it is off the tour.
With no county open it ends the Answer and holds the state; with a county open,
**Background facts (not in the estimate)** in the county's short view opens the county's.

- **Top five moves.** In a county, the **Migration** tab ends with "Top five moves, tax filers":
  the five counties most people moved in from and the five they moved out to, from the IRS
  county-to-county files. These are tax filers, not all residents. The public site shows the
  one local-app line here: the pairs are not in the static files.
- **Sun and shade.** "Homes with a sunny yard, by season": one row each for December 21,
  March 20, June 21 and September 22, in that order, with the middle value and its range. A
  yard counts as sunny when at least half of it gets the day's hours of direct sun on a clear
  day; the yardstick sentence under the rows says which hours and where the test comes from.
  The basis line says how many sampled tiles the share is worked out from; it is not measured in
  every place. The limits follow, largest first (trees, modelled building heights, lot lines,
  clear sky, four days only). A state where the sample has not been run says "Not in this
  build".
- **Sun geometry.** A table in the same tab: for the four days, the sun's height at solar
  noon, the noon shadow of three typical building types, and the hours of sun lost north of a
  building at four distances. It is worked out at the middle latitude of where the state's
  residents live, with the southern and northern ends as the range. Plain geometry: flat
  ground, a long wall, clear sky.
- **Sunny yard on the map.** While a county is open on the Answer, the **Map** section's **Sunny yard**
  shades each county by its fifth within the state for one day; the day row under it picks
  the day. Pointing at a county shows its share and range. A county with no value is hatched
  "Unknown", never drawn as the lowest fifth. The key repeats "Background facts. Not used in
  the estimate." and notes that county differences mostly follow the housing mix (detached or
  attached homes; urban or rural) more than the sun. Elsewhere the layer is greyed with
  the reason; 3D is off while it is on.
 **Patterns** set two of these measures side by side across the counties, from
pairs declared in advance. Each chart says it is "a prompt for a question, not a finding".
`make context STATE=PA` builds these facts on your computer
([method](methods/context.md)).

### 4. Methods & GitHub

A plain page to read, with no map: the method, the data and the code. On top, a **View the
code on GitHub** button and four short cards in plain words: **Data we use**, **Methods**,
**Baseline**, and **Model and techniques**, each with a link to the document that holds the
detail. Below them, **The full detail** for the state in view. It is answer 4, **How sure**,
and its parts come in that order: **Evidence grade** (the confidence signals: each
county's coverage and the outside evidence per reform) → **Back-test** (validation, the
baseline rule contest, error by place, the baseline card) → **What is judgement** (the
Assumption Ledger, take-up beside the record, the data report card) → **What would flip it**
(the sparse-data test and the ADU take-up × cost grid) → **Second opinions** (the county model
check and its county map), then the sources, the glossary and downloads. A small label on each card names its
step. A row of buttons at the top of the full detail jumps to each part. Each part is a short card (one line and a few points); press
**Details** on a card for its full tables and text, or **Open all details** to open them all.

- **Data report card:** each model input, whether it is used, available, assumed or missing, its
  tier, edition, coverage and limits.
- **Sources:** source, version, access date, licence, cleaning and limits.
- **Assumption Ledger:** every assumption, searchable.
- **Validation:** the baseline backtest: each simple projection rule scored on years it did not
  see, and the rule the baseline uses.
- **Baseline rule contest:** every rule's typical miss, typical error, how often its range caught
  the real total and how wide the range was, with the winner and the choosing rule (written
  before any score was computed; the coverage it reads was redefined twice since, and every
  state's rule is the "closest coverage" fallback because no rule reached the band). Below it: the stress ranges (the baseline's range if the
  next five years look like past slump years, or past boom years) and the surge-year note.
- **Sparse-data test and ADU sensitivity** (folded, under the confidence card): the method with
  less data, and ADU take-up with construction cost (see [Comparisons](#comparisons)).
- **Baseline card:** what the baseline is built from: the past years it reads, the
  permit columns it counts (the Census Building Permits Survey's estimated units in 1-, 2-, 3-4
  and 5+ unit buildings), the data release and the date it was posted, the information cutoff
  (nothing released after it is used), the projected years 2027-2031 and the gap year 2026, a
  2026 nowcast from this year's monthly permits (no estimate uses it; when the level the baseline
  carries is outside the nowcast range, a warning and the baseline at the nowcast's pace are
  shown beside it, never in its place), for Pennsylvania the 2022-2025 window sensitivity
  (disclosed, never subtracted from any result), the baseline under each of the seven rules, and
  the state reconciliation (the rule applied to the state's own yearly totals, "matched" when it
  equals the baseline's middle value). Each row opens to
  its formula, sources and assumption ids. The State screen shows the same card folded under the
  key figures.
- **County model check** ("A second opinion on the baseline"): the shipped baseline and the
  national county model's state total side by side, whether the two ranges overlap, how the
  county model did on past years (all four models, for the test picked), what moves it, and its
  limits. It never changes an estimate. Until the model is fitted it says it is not in this build.
- **Take-up: judgement beside the record.** The two take-up rates that are team judgement, beside
  what real places did: what was measured, what was bounded, and the result, for ADUs
  (California's permits) and missing middle (six cities that allowed 2 to 4 homes). The
  benchmark stays the headline. Method: [take-up fitted to real places](methods/takeup_fit.md).
- **Glossary** and **Downloads** (the results table, the brief and the data files).

## Everywhere

- **Explain this number.** Every underlined number opens a panel with what it is, its likely
  range, the formula, its inputs, the assumptions behind it and the sources.
- **Grey means no result.** "No data" is shown in grey and never counts as a result.

### How numbers are written

- **One rounding rule.** Every number from the engine (homes, dollars, percent of the baseline)
  is written to three significant figures, the same on every screen, slide, brief, download
  sentence and question-box answer. Homes are whole numbers; a value under one keeps its three
  figures so it does not read as zero. Exact counts (counties, rows, draws) are written whole.
- **Shares of draws** ("in X% of the modeled draws") are whole percents with their Monte Carlo
  standard error, never finer than the draws support.
- **Rounding is for reading only.** The record keeps its full value: "explain this number"
  shows it unrounded, and verdict classes and rankings are decided on the unrounded values.
- **Near ties.** When the two reforms that add most have overlapping likely ranges, their
  verdicts and the ranking in Compare say "Too close to call at the middle", name both, and give
  the share of the modeled draws in which the first adds more, with its Monte Carlo standard
  error. That share is worked out draw by draw on the same simulated futures.

## Evidence labels

Every input in the Assumption Ledger gets one of six labels in each state, saying what it rests
on there. Fixed rules give the label (`assumptions/evidence_classes.yaml`); nobody types it for
one input. The words are the rule file's own:

| Label | What it means |
|---|---|
| **Local evidence** | Measured or read for this state. |
| **Official law** | Set by an enacted state statute or rule, read from its official text; the share of lots it reaches may still rest on team judgement. |
| **Transferred data** | Measured elsewhere and borrowed, or a national default range. |
| **Judgement** | Team judgement, with a deliberately wide range, waiting for evidence. |
| **Not measured** | Not measured in this state, so no range is shown; this is never the same as zero. |
| **Set by the Challenge** | Set by the Challenge Handbook's definition of the benchmark reform. |

Each run's record (the JSON the local app exports, and the saved run files of the public site)
carries, for each reform, how many of its inputs have each label, the label of its top three
drivers (when the drivers were worked out), and "not measured" when its range is hidden. It also says what kind of range each
headline is, as a short tag:

- the baseline's range is a **back-tested range**: ranges built this way were checked against
  past permit totals (a state with no back-test count yet says so);
- a reform's range is a **simulation range, not checked against past reforms**: it spreads the
  ledger's likely ranges given the baseline, and has not been checked against what past reforms
  produced.

These labels are separate from the **evidence grade** (Good, Partial or Thin for each county's
coverage), which the grade chip beside a headline range shows. The labels and the grade are
never added into one score.

## Slides

**Open slides** (in the **Share and export** menu) or **Open the full slides** (on the last page
of the Story) opens a 16:9 slide view of the current scenario, written by the engine from the
same run: a summary, one slide per reform, the top drivers (for one reform), the package waterfall
(for several) and the limits. Every slide footer carries the full stamp line: the scenario and
state, "Frozen" and the date the law and data were read, the run's three fingerprints (code,
data, assumptions) and the short run id; it may wrap to two lines. Left and Right (or Home and
End) move between slides; the next slide fades in with a small move in the direction you go,
and its range and charts build in the first time only. "Read as page" shows the same content as
plain text. "Print or PDF" prints one slide per page, each in its final state. With reduced
motion, slides change at once.

## Explanation cards

Four short cards help you judge a result. Each has one line on top, one picture, and more behind
the (i).

- **How sure: two separate signals.** On the left, how well the baseline's past ranges caught
  what was really permitted. On the right, how much outside evidence exists for each reform type
  (tested elsewhere, observed elsewhere, law on record). The two are never added into one score.
- **Is this rate plausible?** Our likely range of homes per 1,000 eligible lots per year (or per
  100,000 residents) on a strip, beside rates seen in real places. Point at or tab to a dot to see
  the place and its caveat. When nothing comparable has been observed, the card says so.
- **What would move it.** The step that loses the most homes (the binding factor), who can act on
  it, how much a named change (for example easier homeowner financing) would add or remove as a
  likely range, the evidence grade, and one thing to check next. For a county it shows the
  county's range. It runs extra model runs, so the static website shows it only where it was
  saved; the local app (`make app`) always can.
- **Is the rule in force?** One row per law or bill that touches the reform here, for example
  "Legally effective · local guidance issued · permit results not yet published". A pending bill
  shows as pending and does not change the baseline. Each row says the day its record was last
  checked against the official text. A rule no longer in force on the day shown (for example a
  bill whose text now lives in the amended code section) is folded under "Earlier rules".
  "Sources and dates" lists every step's date and source.

Where they appear: on the **Why** tab's Decision part (what would move it, is this rate
plausible, is the rule in force; for a Pennsylvania bill, only "is the rule in force", under the
ADU reform); on **Methods & GitHub**, under the back-test (how sure); in the **county panel** when
exactly one reform is on (what would move it there, is the rule in force there; local app only);
and for a county open on the **Answer** (is the rule in force, in its short view with one
reform on; for each reform switched on, or all five, and how sure, in its full profile).

## How much reform?

A reform can go further or less far than its benchmark. The **policy dial** shows what each
step does. Open it on the **Why** tab: in the Decision part, open **Variants** (never the
headline) and press **How much reform?** (the five benchmark reforms only).

- **The dial** snaps to the levels the model actually ran, for example how many eligible lots
  an ADU rule reaches. The benchmark level is marked. Drag it, or tab to it and use the arrow
  keys (Home and End jump to the ends).
- **At the chosen level:** the middle estimate of homes added in 2027-2031 and its likely range.
- **Each step:** about how many homes one more step adds, and a note when the steps add less and
  less (diminishing returns).
- **The chart** shows every level at once: the line is the middle estimate, the band the likely
  range (P10 to P90). "Table" shows the same values.
- **What would it take?** Pick a number of homes; the card names the level that gets there in the
  middle future and in 9 of 10 futures, or says "out of reach" when no level the model ran does.
- **ADUs** have two dials (how many lots the rule reaches, and the owner-occupancy rule) with a
  switch, plus a sentence on how much homeowner take-up alone would need to change.

Every other reform stays at its benchmark, and every level uses the same simulated futures, so
the levels differ only because of the dial. The (i) gives the rules behind each sentence.

## Comparisons

Four more cards answer bigger questions. Each sits in a folded section and is worked out only
when you open it. On a large state the first time after the app starts can take about a
minute; the card says "Computing…" meanwhile. After that it opens at once.

- **How the reforms add up** (Compare, under **Expand**, **More comparisons**): the five reforms
  run alone and added up, each named overlap or saving between them, and all five together, as a
  waterfall. The (i) has each reform alone beside "last in" (all five minus the other four).
- **Does the order of the reforms hold?** (same section): the reforms from most to fewest homes
  with their likely ranges, the cases where moving one input to its low or high end changed the
  order, and how often one reform adds more than another across the simulated futures.
- **With less data** (Methods & GitHub, in **Sparse-data test and ADU sensitivity**): the same
  method run with fewer inputs (data tiers 2, 1 and 0), to show how it behaves in a state with
  less complete data: the likely range per tier, how far the middle moves, how much wider the
  range gets, and which missing dataset hurts most.
- **ADU take-up and construction cost together** (same section): a 5 x 5 grid of added ADUs as
  both inputs move. Point at or tab to a cell for its likely range; the benchmark cell is marked.

On the static website these cards say "These comparisons need the local app (make app)." unless
that state's comparisons were saved with the site.

## Export

The **Share and export** menu offers these exports, for the scenario named at its top:

- **Full record (HTML):** saves the engine's full brief, every number with its source, as a page; open it and print to PDF. The **Hearing brief** is the short two-page brief.
- **Slides (PDF):** opens the slides and the print dialog.
- **Table (CSV):** every state and county result of the current scenario with its range.
- **Hearing brief (PDF):** two pages for a hearing memo, opened in a new tab to print: the
  question, the answer as a likely range with what the headline counts (for ADUs, by default the
  homes the permit survey counts, with the counts that include attached ADUs and every locally
  authorized ADU beside it), the baseline card, what the law changes (when
  known), the main drivers, what is unknown, the limits, and the run id with the command that
  rebuilds it. The State screen's Results panel has a **Hearing brief** button too; when the
  brief is not available (for example custom assumptions on the website) the button is greyed
  out and says why. From the command line: `visionhousing hearing-brief --state PA --reforms adu`.

Each file carries the code, data and assumption fingerprints, so anyone can rerun it. The static
website holds these for each reform alone, all five together and the baseline; other mixes need
the local app (`make app`).

## Share link

**Share link** in the **Share and export** menu copies the page address. The whole scenario lives in the address: the state, the reforms that are on, and every assumption you changed. Anyone who opens the link sees the same scenario and place. The map layer and the open tab are not in the link. There are no accounts and nothing is saved on a server.

The baseline housing cycle (Low, Central, High, under the Assumptions tab of a reform) is part of
the link too: `preset=low` or `preset=high` (Central is the default and is not written).

A link is never quietly changed into another view. If a link has parts this version cannot use
(an unknown reform, a bad assumption value, a link from a newer version, or the old `p` view
preset, which is no longer used), a note at the top lists what was left out. On the website, a
link with changed assumptions or a non-default housing cycle says **Custom scenario, not on this site** and shows no number;
open it in the local app, or press **Use the default assumptions instead**.
