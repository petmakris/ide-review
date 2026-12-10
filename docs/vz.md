# The map diagram

`/app-map` draws an application as a **map**: columns of boxes, arrows that route themselves round them, and a build-up
that shows one part at a time. Claude writes a JSON spec (`map` in the app map's `source.json`); the `map_svg` module of
the webcompanion package (`webcompanion.visuals.map_svg`) measures, lays out and draws the SVG, and `skills/app_map`
turns it into the shapes the IntelliJ plugin paints.

## Checking a drawing

    uv run tools/vz_check.py check out.svg                              # Chromium: every fault, in every frame, light and dark PNGs
    uv run tools/vz_check.py frames out.svg --out DIR --mode build|route   # one PNG per step

A drawing is done when `vz_check.py check` reports 0 faults and its light and dark PNGs look right.

## Rules for every diagram

- **The title is the claim**, a sentence with a verb, inside the drawing (`title`). It works alone on a slide.
- **Every word carries a fact**: a real name, a number, a consequence. A line that only restates the box name goes.
- **Real values only.** A made-up example is labelled "example".
- **Four colours, each with one meaning.** `blue` the AI or model path, `red` the central mechanism or the risky part, `green` where a rule holds or what passes, `amber` a warning, a cost or a workaround. No colour is ordinary.
- **`code` spans** in backticks become mono: names of functions, fields, routes.
- **Arrows point the way the call goes.** A dependency arrow points from the module that provides the code to the module that uses it, and the legend says so.

## Map spec

    {
      "title": "Three kinds of caller, one set of rules: every path ends in the same services",
      "subtitle": "optional",
      "columns": ["Who asks", "Entry point", "The tool layer", "The services"],
      "boxes": [
        {"id": "chat", "col": 0, "row": 1, "tone": "blue", "name": "A person in the app's chat",
         "lines": ["\"I paid the electricity bill\""], "b": 1, "r": 1},
        {"id": "ask", "col": 1, "row": 1, "tone": "blue", "name": "Ask Ledger", "b": 2, "r": 1,
         "lines": ["ctx: person, household, all scopes", {"text": "a card first for 31 tools", "tone": "blue", "r": 2}],
         "children": [{"id": "gemini", "tone": "blue", "name": "Gemini", "lines": ["picks `mark_paid` of 46 tools"], "r": 2}]},
        {"id": "services", "col": 3, "row": 1, "rows": 2, "tone": "green", "name": "Ledger services", "b": 4, "r": 4,
         "lines": ["the rules live here", {"text": "`bills.pay`", "gap": true}]}
      ],
      "zones": [{"label": "defined once, shared by both AI entry points", "tone": "red", "boxes": ["runtool", "tools"]}],
      "arrows": [
        {"from": "chat", "to": "ask", "tone": "blue", "b": 2},
        {"from": "rest", "to": "services", "label": "calls the services directly", "path": "hv", "b": 4},
        {"layer": "route", "from": "ask", "to": "runtool", "tone": "blue", "n": 3, "r": 3, "mono": true,
         "label": "runTool(mark_paid, args, ctx)"}
      ],
      "legend": [{"label": "calls"}, {"tone": "blue", "label": "an AI call"}, {"tone": "amber", "dash": true, "label": "a rule copied by hand"}],
      "captions": {"build": [{"title": "Who asks", "text": "…"}], "route": [{"title": "…", "text": "…"}]}
    }

- **Boxes** sit on a grid: `col`, `row`, and `cols` / `rows` to span. Boxes in a column share its width; a box is as tall as its lines unless it spans rows or says `"fill": true`. `children` stack inside a box under its lines. A line is text, or `{text, tone, mono, gap, b, r}`; `gap` adds space above it.
- **Zones** draw a dashed frame round boxes, with a label that wraps. A process or a service is a zone: its label is its name and port (`"talk server, port 8766"`) and its boxes are the parts it serves, so a named part is a box of its own and never only a column header.
- **Arrows** route themselves at right angles round other boxes. `path` forces a shape (`straight`, `hv`, `vh`, `hvh`); `offset` moves one sideways in px; `points` gives the corners outright. `"dash": true` draws the arrow dashed, and with `"tone": "red"` and the label `never` it is a relation that must not happen (a page that must not reach the database). Two arrows leaving or reaching the same point are spread apart. A label finds a spot beside its arrow clear of every box, label and line; when there is none, the gap widens.
- **Build** (`b` on any box, line, zone or arrow): the step at which the part appears when the map is built up. A child or a line takes its box's step unless it has its own.
- **Route** (`r`, and `"layer": "route"` arrows with a badge number `n`): the step at which a part joins the request's path. Route arrows show only while following the request; structure arrows (`layer` base) show only otherwise; parts the route never touches are dimmed.
- **Captions** for each mode, one `{title, text}` per step, show under the diagram while it plays.
